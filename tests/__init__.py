"""Tests import the stdlib library `pytenda` directly from the integration folder.

Importing it as custom_components.tenda_ch7.pytenda would pull in the Home
Assistant parts of the integration, so the folder is put on sys.path instead.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "custom_components", "tenda_ch7"))
