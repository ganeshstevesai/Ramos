#!/usr/bin/env python3
"""
Validation script to check imports and basic functionality of all modules.
Run this from the project root directory.
"""

import sys
import os
import importlib
from pathlib import Path

# Add current directory to path
sys.path.insert(0, os.getcwd())

def test_import(module_name):
    """Test if a module can be imported without errors."""
    try:
        module = importlib.import_module(module_name)
        print(f"✓ {module_name} imported successfully")
        return module
    except ImportError as e:
        print(f"✗ {module_name} failed to import: {e}")
        return None
    except Exception as e:
        print(f"⚠ {module_name} imported but has runtime error: {e}")
        return None

def test_module_functionality(module, module_name):
    """Test basic functionality of a module."""
    issues = []

    if module_name == 'VerdictIQ.utils':
        # Check if key functions exist
        required_functions = [
            'convert_to_canonical',
            'ingest_juror_rows',
            'create_studies',
            'process_anchor_results',
            'process_fault_distribution',
            'build_summary'
        ]
        for func in required_functions:
            if not hasattr(module, func):
                issues.append(f"Missing function: {func}")
            else:
                print(f"  ✓ Function {func} exists")

    elif module_name == 'VerdictIQ.router':
        # Check if router has expected attributes
        if not hasattr(module, 'router'):
            issues.append("Missing router attribute")
        else:
            print("  ✓ Router attribute exists")

    elif 'router' in module_name:
        # Generic router check
        if hasattr(module, 'router'):
            print("  ✓ Router attribute exists")
        else:
            issues.append("Missing router attribute")

    elif module_name == 'VICP_Attorney_Fees.utils.ledger_pipeline':
        required_functions = ['process_ledger_data']
        for func in required_functions:
            if hasattr(module, func):
                print(f"  ✓ Function {func} exists")
            else:
                issues.append(f"Missing function: {func}")

    # Add more specific checks for other modules as needed

    return issues

def main():
    print("Validating all project modules...\n")

    # List of all modules to test with their expected functionality
    modules_to_test = [
        ('admin.router', 'Admin router'),
        ('casevalue.router', 'CaseValue router'),
        ('VerdictIQ.router', 'VerdictIQ router'),
        ('VerdictIQ.utils', 'VerdictIQ utilities'),
        ('VICP_Prediction.router', 'VICP Prediction router'),
        ('Playbook_chatbot.router', 'Playbook Chatbot router'),
        ('Injury_Intelligence.router', 'Injury Intelligence router'),
        ('MVA_Platform.router', 'MVA Platform router'),
        ('VICP_Attorney_Fees.router', 'VICP Attorney Fees router'),
        ('Settlement_Predictor.router', 'Settlement Predictor router'),
        ('Vehicle_loss_Analyzer.router', 'Vehicle Loss Analyzer router'),
        ('FAA_MedCert_Case_Builder.router', 'FAA MedCert Case Builder router'),
        ('VICP_Attorney_Fees.utils.ledger_pipeline', 'Ledger Pipeline utilities'),
        ('Playbook_chatbot.chat_service.nafi_tutorial', 'NAFI Tutorial service'),
        ('MVA_Platform.outlook_utils', 'Outlook utilities'),
        ('FAA_MedCert_Case_Builder.services.ingestion_pipeline', 'Ingestion Pipeline service')
    ]

    success_count = 0
    total_count = len(modules_to_test)

    for module_name, description in modules_to_test:
        print(f"\nTesting {description} ({module_name}):")
        module = test_import(module_name)

        if module:
            functionality_issues = test_module_functionality(module, module_name)
            if not functionality_issues:
                success_count += 1
                print(f"✓ {description} is fully functional")
            else:
                print(f"⚠ {description} has functionality issues:")
                for issue in functionality_issues:
                    print(f"  - {issue}")
        else:
            print(f"✗ {description} failed to load")

    print(f"\n{'='*50}")
    print(f"Validation complete: {success_count}/{total_count} modules are fully functional")

    if success_count == total_count:
        print("🎉 All modules are working correctly!")
    else:
        print("❌ Some modules have issues. Check the output above.")
        print("\nCommon fixes:")
        print("- Missing database models: Add them to db.py")
        print("- Import path issues: Check sys.path adjustments")
        print("- Missing dependencies: Install required packages")

if __name__ == "__main__":
    main()