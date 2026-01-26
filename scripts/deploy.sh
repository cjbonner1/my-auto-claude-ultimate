#!/bin/bash

###############################################################################
# Auto Claude - Deployment Script
###############################################################################
#
# PURPOSE:
# This script automates the deployment process for Auto Claude desktop app.
# It supports both test (local) and production (GitHub release) environments.
#
# USAGE:
#   ./scripts/deploy.sh test              # Build and package locally for testing
#   ./scripts/deploy.sh test --platform mac|win|linux
#   ./scripts/deploy.sh prod              # Validate and prepare for production release
#   ./scripts/deploy.sh prod --dry-run    # Production dry-run (no actual release)
#
# ENVIRONMENTS:
#   test  - Builds the app locally for testing before release
#   prod  - Validates readiness and provides instructions for production release
#
# REQUIREMENTS:
#   - Node.js 24+ and npm 10+
#   - Python 3.11+ (for bundling)
#   - Git (clean working directory for prod)
#
###############################################################################

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Script directory and project root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
FRONTEND_DIR="$PROJECT_ROOT/apps/frontend"

# Default values
ENVIRONMENT=""
PLATFORM=""
DRY_RUN=false
SKIP_TESTS=false

###############################################################################
# Helper Functions
###############################################################################

log_header() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║              Auto Claude - Deployment Script                  ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════════╝${NC}"
    echo ""
}

log_info() {
    echo -e "${CYAN}ℹ️  $1${NC}"
}

log_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

log_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

log_error() {
    echo -e "${RED}❌ $1${NC}"
}

log_section() {
    echo ""
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo ""
}

show_usage() {
    echo "Usage: $0 <environment> [options]"
    echo ""
    echo "Environments:"
    echo "  test              Build and package locally for testing"
    echo "  prod              Validate and prepare for production release"
    echo ""
    echo "Options:"
    echo "  --platform <os>   Build for specific platform: mac, win, linux (test only)"
    echo "  --dry-run         Run validation without executing (prod only)"
    echo "  --skip-tests      Skip running tests before build"
    echo "  --help            Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 test                    # Build for current platform"
    echo "  $0 test --platform mac     # Build for macOS"
    echo "  $0 test --platform win     # Build for Windows"
    echo "  $0 test --platform linux   # Build for Linux"
    echo "  $0 prod                    # Full production validation"
    echo "  $0 prod --dry-run          # Production dry-run"
    echo ""
}

###############################################################################
# Validation Functions
###############################################################################

check_dependencies() {
    log_section "CHECKING DEPENDENCIES"

    local missing_deps=()

    # Check Node.js
    if command -v node &> /dev/null; then
        local node_version=$(node -v | sed 's/v//')
        local node_major=$(echo "$node_version" | cut -d. -f1)
        if [ "$node_major" -lt 24 ]; then
            log_warning "Node.js version $node_version found, 24+ recommended"
        else
            log_success "Node.js $node_version"
        fi
    else
        missing_deps+=("node")
        log_error "Node.js not found"
    fi

    # Check npm
    if command -v npm &> /dev/null; then
        local npm_version=$(npm -v)
        log_success "npm $npm_version"
    else
        missing_deps+=("npm")
        log_error "npm not found"
    fi

    # Check Python
    if command -v python3 &> /dev/null; then
        local python_version=$(python3 --version | cut -d' ' -f2)
        log_success "Python $python_version"
    else
        missing_deps+=("python3")
        log_error "Python 3 not found"
    fi

    # Check Git
    if command -v git &> /dev/null; then
        local git_version=$(git --version | cut -d' ' -f3)
        log_success "Git $git_version"
    else
        missing_deps+=("git")
        log_error "Git not found"
    fi

    if [ ${#missing_deps[@]} -gt 0 ]; then
        log_error "Missing dependencies: ${missing_deps[*]}"
        exit 1
    fi

    log_success "All dependencies satisfied"
}

check_git_status() {
    log_section "CHECKING GIT STATUS"

    cd "$PROJECT_ROOT"

    # Check if we're in a git repo
    if ! git rev-parse --is-inside-work-tree &> /dev/null; then
        log_error "Not inside a git repository"
        exit 1
    fi

    # Get current branch
    local current_branch=$(git branch --show-current)
    log_info "Current branch: $current_branch"

    # Check for uncommitted changes (for prod only)
    if [ "$ENVIRONMENT" = "prod" ]; then
        local status=$(git status --porcelain)
        if [ -n "$status" ]; then
            log_warning "Uncommitted changes detected:"
            echo "$status"
            echo ""
            if [ "$DRY_RUN" = false ]; then
                log_error "Please commit or stash changes before production deployment"
                exit 1
            else
                log_warning "Would fail in non-dry-run mode"
            fi
        else
            log_success "Working directory is clean"
        fi
    else
        log_info "Skipping clean check for test environment"
    fi

    # Check remote sync (for prod)
    if [ "$ENVIRONMENT" = "prod" ]; then
        git fetch origin --quiet 2>/dev/null || true
        local behind=$(git rev-list HEAD..origin/$current_branch --count 2>/dev/null || echo "0")
        if [ "$behind" -gt 0 ]; then
            log_warning "Branch is $behind commit(s) behind origin"
        else
            log_success "Branch is up to date with origin"
        fi
    fi
}

check_version() {
    log_section "CHECKING VERSION"

    local package_json="$FRONTEND_DIR/package.json"

    if [ ! -f "$package_json" ]; then
        log_error "package.json not found at $package_json"
        exit 1
    fi

    # Extract version using node for reliability
    local version=$(node -p "require('$package_json').version")
    log_info "Current version: $version"

    # Check if version tag already exists (for prod)
    if [ "$ENVIRONMENT" = "prod" ]; then
        if git tag -l "v$version" | grep -q "v$version"; then
            log_warning "Tag v$version already exists"
            log_info "Use 'node scripts/bump-version.js' to bump the version first"
        else
            log_success "Version v$version is ready for release"
        fi
    fi

    echo "$version"
}

check_changelog() {
    log_section "CHECKING CHANGELOG"

    local changelog="$PROJECT_ROOT/CHANGELOG.md"
    local version="$1"

    if [ ! -f "$changelog" ]; then
        log_warning "CHANGELOG.md not found"
        return 1
    fi

    # Check if version entry exists
    if grep -q "## $version" "$changelog"; then
        log_success "CHANGELOG.md has entry for version $version"
        return 0
    else
        log_warning "CHANGELOG.md does not have entry for version $version"
        log_info "Add an entry before creating a production release"
        return 1
    fi
}

###############################################################################
# Build Functions
###############################################################################

install_dependencies() {
    log_section "INSTALLING DEPENDENCIES"

    cd "$FRONTEND_DIR"

    if [ ! -d "node_modules" ] || [ "package.json" -nt "node_modules" ]; then
        log_info "Installing npm dependencies..."
        npm install
        log_success "Dependencies installed"
    else
        log_info "Dependencies already up to date"
    fi
}

run_tests() {
    if [ "$SKIP_TESTS" = true ]; then
        log_info "Skipping tests (--skip-tests flag)"
        return 0
    fi

    log_section "RUNNING TESTS"

    cd "$FRONTEND_DIR"

    log_info "Running unit tests..."
    if npm run test -- --run; then
        log_success "All tests passed"
    else
        log_error "Tests failed"
        exit 1
    fi

    log_info "Running type check..."
    if npm run typecheck; then
        log_success "Type check passed"
    else
        log_error "Type check failed"
        exit 1
    fi

    log_info "Running linter..."
    if npm run lint; then
        log_success "Lint check passed"
    else
        log_error "Lint check failed"
        exit 1
    fi
}

build_app() {
    log_section "BUILDING APPLICATION"

    cd "$FRONTEND_DIR"

    log_info "Building Electron app..."
    npm run build
    log_success "Build completed"
}

package_app() {
    log_section "PACKAGING APPLICATION"

    cd "$FRONTEND_DIR"

    local package_cmd="npm run package"

    # Determine platform
    if [ -n "$PLATFORM" ]; then
        case "$PLATFORM" in
            mac|macos|darwin)
                package_cmd="npm run package:mac"
                log_info "Packaging for macOS..."
                ;;
            win|windows)
                package_cmd="npm run package:win"
                log_info "Packaging for Windows..."
                ;;
            linux)
                package_cmd="npm run package:linux"
                log_info "Packaging for Linux..."
                ;;
            *)
                log_error "Unknown platform: $PLATFORM"
                log_info "Valid platforms: mac, win, linux"
                exit 1
                ;;
        esac
    else
        log_info "Packaging for current platform..."
    fi

    if $package_cmd; then
        log_success "Packaging completed"

        # Show output
        log_section "BUILD ARTIFACTS"
        echo "Output directory: $FRONTEND_DIR/dist/"
        echo ""
        ls -la "$FRONTEND_DIR/dist/" 2>/dev/null || log_warning "No artifacts found in dist/"
    else
        log_error "Packaging failed"
        exit 1
    fi
}

###############################################################################
# Deployment Functions
###############################################################################

deploy_test() {
    log_header
    log_info "Environment: TEST (local build)"
    echo ""

    check_dependencies
    check_git_status

    local version=$(check_version)

    install_dependencies
    run_tests
    build_app
    package_app

    log_section "TEST DEPLOYMENT COMPLETE"
    echo -e "${GREEN}The application has been built and packaged for testing.${NC}"
    echo ""
    echo "Next steps:"
    echo "  1. Test the packaged application in $FRONTEND_DIR/dist/"
    echo "  2. Verify all features work correctly"
    echo "  3. When ready, run: $0 prod"
    echo ""

    # Platform-specific run instructions
    echo "To run the packaged app:"
    case "$(uname -s)" in
        Darwin)
            echo "  npm run start:packaged:mac"
            ;;
        Linux)
            echo "  npm run start:packaged:linux"
            ;;
        MINGW*|MSYS*|CYGWIN*)
            echo "  npm run start:packaged:win"
            ;;
    esac
    echo ""
}

deploy_prod() {
    log_header
    log_info "Environment: PRODUCTION"
    if [ "$DRY_RUN" = true ]; then
        log_warning "DRY RUN MODE - No actual deployment will occur"
    fi
    echo ""

    check_dependencies
    check_git_status

    local version=$(check_version)

    # Validate changelog
    check_changelog "$version" || true

    if [ "$DRY_RUN" = false ]; then
        install_dependencies
        run_tests
    else
        log_info "[DRY RUN] Would install dependencies"
        log_info "[DRY RUN] Would run tests"
    fi

    log_section "PRODUCTION DEPLOYMENT CHECKLIST"

    echo -e "${YELLOW}Before proceeding with production release:${NC}"
    echo ""
    echo "  [ ] All tests pass locally"
    echo "  [ ] CHANGELOG.md is updated for version $version"
    echo "  [ ] Version bump committed (use: node scripts/bump-version.js)"
    echo "  [ ] Branch pushed to origin"
    echo "  [ ] PR created and approved (if using branch protection)"
    echo ""

    log_section "RELEASE PROCESS"

    echo "Auto Claude uses GitHub Actions for production releases."
    echo ""
    echo "To create a production release:"
    echo ""
    echo -e "  ${CYAN}1. Bump version (if not already done):${NC}"
    echo "     node scripts/bump-version.js patch   # or minor/major"
    echo ""
    echo -e "  ${CYAN}2. Update CHANGELOG.md with release notes${NC}"
    echo ""
    echo -e "  ${CYAN}3. Commit and push:${NC}"
    echo "     git add ."
    echo "     git commit -m \"chore: prepare release v$version\""
    echo "     git push origin <branch>"
    echo ""
    echo -e "  ${CYAN}4. Create PR to main branch${NC}"
    echo "     gh pr create --base main --title \"Release v$version\""
    echo ""
    echo -e "  ${CYAN}5. Merge PR to main${NC}"
    echo "     This triggers GitHub Actions to:"
    echo "     - Create git tag v$version"
    echo "     - Build binaries for all platforms"
    echo "     - Create GitHub release with artifacts"
    echo "     - Update README with new version"
    echo ""

    if [ "$DRY_RUN" = true ]; then
        log_section "DRY RUN SUMMARY"
        echo "Would deploy version: $version"
        echo "All validation checks: $([ -z "$(git status --porcelain)" ] && echo "PASSED" || echo "WARNINGS")"
        echo ""
        log_info "Run without --dry-run to proceed with actual checks"
    fi

    log_section "BETA RELEASES"

    echo "For beta releases, use the GitHub Actions workflow:"
    echo ""
    echo "  1. Go to: Actions > Beta Release > Run workflow"
    echo "  2. Enter version (e.g., 2.8.0-beta.1)"
    echo "  3. Optionally enable dry-run to test first"
    echo ""
}

###############################################################################
# Main Entry Point
###############################################################################

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        test|prod)
            ENVIRONMENT="$1"
            shift
            ;;
        --platform)
            PLATFORM="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --skip-tests)
            SKIP_TESTS=true
            shift
            ;;
        --help|-h)
            show_usage
            exit 0
            ;;
        *)
            log_error "Unknown argument: $1"
            show_usage
            exit 1
            ;;
    esac
done

# Validate environment
if [ -z "$ENVIRONMENT" ]; then
    log_error "Environment not specified"
    show_usage
    exit 1
fi

# Validate platform flag usage
if [ -n "$PLATFORM" ] && [ "$ENVIRONMENT" = "prod" ]; then
    log_warning "--platform flag is only used with 'test' environment"
fi

# Run appropriate deployment
case "$ENVIRONMENT" in
    test)
        deploy_test
        ;;
    prod)
        deploy_prod
        ;;
    *)
        log_error "Invalid environment: $ENVIRONMENT"
        show_usage
        exit 1
        ;;
esac
