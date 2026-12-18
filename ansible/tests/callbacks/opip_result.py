"""Test helper: writes the result of the opip_collect task to $OPIP_RESULT_FILE."""

import json
import os

from ansible.plugins.callback import CallbackBase


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "aggregate"
    CALLBACK_NAME = "opip_result"
    CALLBACK_NEEDS_ENABLED = True

    def v2_runner_on_ok(self, result):
        if result._task.action.endswith("opip_collect"):
            with open(os.environ["OPIP_RESULT_FILE"], "w", encoding="utf-8") as stream:
                json.dump(result._result, stream)
