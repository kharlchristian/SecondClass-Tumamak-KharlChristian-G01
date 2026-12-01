#!/usr/bin/env python
import os
import sys


def main():
    if "DJANGO_SETTINGS_MODULE" not in os.environ:
        settings_module = "config.test_settings" if sys.argv[1:2] == ["test"] else "config.settings"
        os.environ["DJANGO_SETTINGS_MODULE"] = settings_module
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Django could not be imported. Install the dependencies with "
            "`pip install -r requirements.txt`."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
