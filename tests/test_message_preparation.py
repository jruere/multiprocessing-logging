from __future__ import absolute_import, division, unicode_literals

import logging
import multiprocessing as mp
import pickle
import unittest
from io import StringIO

from multiprocessing_logging import MultiProcessingHandler


class _Message(object):
    def __init__(self, text):
        self.text = text

    def __str__(self):
        return str(self.text)

    def __reduce__(self):
        raise TypeError("Only the rendered message should cross the queue")


def setUpModule():
    if hasattr(mp, "set_start_method"):
        mp.set_start_method("fork", force=True)


class MessagePreparationTest(unittest.TestCase):
    def test_when_message_cannot_be_pickled_then_its_text_can_cross_the_queue(self):
        stream = StringIO()
        subject = MultiProcessingHandler("message-preparation", logging.StreamHandler(stream))
        self.addCleanup(subject.close)
        message = _Message("lazy message")
        record = logging.LogRecord("test", logging.WARNING, __file__, 1, message, (), None)

        prepared = subject._format_record(record)
        received = pickle.loads(pickle.dumps(prepared))

        self.assertEqual("lazy message", received.getMessage())
        self.assertIs(message, record.msg)

    def test_when_message_is_a_template_object_then_arguments_are_formatted_as_in_logging(self):
        stream = StringIO()
        subject = MultiProcessingHandler("message-template", logging.StreamHandler(stream))
        self.addCleanup(subject.close)
        message = _Message("result: %s")
        record = logging.LogRecord("test", logging.WARNING, __file__, 1, message, ("ready",), None)

        prepared = subject._format_record(record)

        self.assertEqual(record.getMessage(), prepared.getMessage())
        self.assertEqual("result: ready", prepared.msg)
        self.assertIsNone(prepared.args)
        self.assertIs(message, record.msg)
        self.assertEqual(("ready",), record.args)

    def test_when_a_child_logs_an_unpickleable_message_then_the_parent_receives_its_text(self):
        stream = StringIO()
        subject = MultiProcessingHandler("child-message", logging.StreamHandler(stream))
        self.addCleanup(subject.close)
        logger = logging.Logger("child-message")
        logger.addHandler(subject)

        def worker():
            logger.warning(_Message("child message"))

        process = mp.Process(target=worker)
        try:
            process.start()
            process.join(5)
            subject.close()

            self.assertFalse(process.is_alive())
            self.assertEqual(0, process.exitcode)
            self.assertEqual("child message\n", stream.getvalue())
        finally:
            if process.is_alive():
                process.terminate()
                process.join()
