#!/usr/bin/env python3
"""Test runner script for backend tests."""
import sys
import os

# Add current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import unittest

# Run tests
loader = unittest.TestLoader()
suite = unittest.TestSuite()

# Add specific test modules
suite.addTests(loader.loadTestsFromName('tests.test_skill_loader'))
suite.addTests(loader.loadTestsFromName('tests.test_rules_loader'))
suite.addTests(loader.loadTestsFromName('tests.test_hook_runner'))
suite.addTests(loader.loadTestsFromName('tests.test_yolo_modes'))

runner = unittest.TextTestRunner(verbosity=2)
result = runner.run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
