"""Test helper: writes the result of the opip_collect task of each cluster to $OPIP_RESULT_FILE."""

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
            # One entry per cluster: a job may run for several clusters at once.
            path = os.environ["OPIP_RESULT_FILE"]
            results = {}
            if os.path.exists(path):
                with open(path, encoding="utf-8") as stream:
                    results = json.load(stream)
            results[result._host.get_name()] = result._result
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(results, stream)
