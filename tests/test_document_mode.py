import unittest
import xml.etree.ElementTree as ET

from xmlstream import (Engine, DocumentFailure, Result, SUBTREE_CLOSED,
                       DOCUMENT_PENDING, DOCUMENT_CONFIRMED, DOCUMENT_FAILED)


def document_mode(queries=None, bindings=None, **kwargs):
    return Engine(queries or {'q': '//x'}, bindings, mode='document', **kwargs)


class ModeSelection(unittest.TestCase):
    def test_default_is_historical_local_mode(self):
        engine = Engine({'q': '//x'})
        out = engine.feed(b'<r><x/></r>') + engine.finish()
        self.assertTrue(engine.document_valid)
        self.assertEqual([r.confirmation for r in out], [SUBTREE_CLOSED])
        self.assertEqual([r.document_id for r in out], [0])
        self.assertEqual(engine.confirmed, ())

    def test_document_mode_aliases(self):
        for kwargs in ({'document_mode': True},
                       {'confirmation_mode': 'document'},
                       {'confirmation': 'document'},
                       {'mode': 'document'}):
            engine = Engine({'q': '//x'}, **kwargs)
            out = engine.feed(b'<r><x/></r>') + engine.finish()
            self.assertEqual([r.confirmation for r in out],
                             [DOCUMENT_CONFIRMED], kwargs)

    def test_conflicting_alias_values_rejected(self):
        with self.assertRaises(ValueError):
            Engine({'q': '//x'}, mode='document', document_mode=False)

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            Engine({'q': '//x'}, mode='eventual')


class DocumentConfirmation(unittest.TestCase):
    DOC = b'<r><x><x/></x><x/></r>'

    def test_pending_until_finish_then_confirmed_in_place(self):
        engine = document_mode({'a': '//x', 'b': '/r/x'})
        out = engine.feed(self.DOC)
        self.assertTrue(out)
        self.assertEqual({r.confirmation for r in out}, {DOCUMENT_PENDING})
        self.assertEqual(len({r.document_id for r in out}), 1)
        self.assertEqual(engine.finish(), [])
        self.assertEqual({r.confirmation for r in out}, {DOCUMENT_CONFIRMED})
        self.assertTrue(engine.document_valid)

    def test_confirmed_identity_order_matches_full_extraction(self):
        queries = {'a': '//x', 'b': '/r/x'}
        local = Engine(queries)
        full = document_mode(queries)
        expected = local.feed(self.DOC) + local.finish()
        delivered = full.feed(self.DOC) + full.finish()
        self.assertEqual([(r.node_id, r.query, r.xml) for r in delivered],
                         [(r.node_id, r.query, r.xml) for r in expected])
        self.assertEqual(full.confirmed,
                         [(r.node_id, r.query, r.expanded_name)
                          for r in expected])

    def test_truncated_document_never_confirms(self):
        engine = document_mode()
        out = engine.feed(b'<r><x/>')
        with self.assertRaises(DocumentFailure) as caught:
            engine.finish()
        self.assertFalse(engine.document_valid)
        self.assertEqual(caught.exception.document_id, out[0].document_id)
        self.assertEqual(out[0].confirmation, DOCUMENT_FAILED)
        self.assertEqual(engine.confirmed, ())

    def test_all_selected_subtrees_closed_is_not_commit(self):
        engine = document_mode()
        out = engine.feed(b'<r xmlns:n="urn:n"><x/>')
        self.assertEqual([r.confirmation for r in out], [DOCUMENT_PENDING])
        with self.assertRaises(DocumentFailure):
            engine.feed(b'</r><y/>')
        self.assertEqual(out[0].confirmation, DOCUMENT_FAILED)

    # Each case is a well-formed prefix with one invalid/malformed tail.
    # Depending on where Expat notices, the failure surfaces during feed
    # (nothing is delivered) or at end of input (already delivered results
    # flip).  Either way no confirmed result may exist, and the failure must
    # identify the same document as anything already delivered.
    TAIL_CASES = [
        ('unclosed-tail', b'<r><x/></r><'),
        ('junk', b'<r><x/></r>junk'),
        ('second-root', b'<r><x/></r><y/>'),
        ('truncated-element', b'<r><x/><y>'),
        ('doctype-after-root', b'<r><x/></r><!DOCTYPE q>'),
        ('external-entity',
         b'<!DOCTYPE r [<!ENTITY e SYSTEM "http://x">]><r><x/>&e;</r>'),
    ]

    def test_malformed_tails_never_confirm(self):
        for name, tail in self.TAIL_CASES:
            engine = document_mode()
            delivered = []
            failure = None
            try:
                delivered = engine.feed(tail)
                engine.finish()
            except DocumentFailure as error:
                failure = error
            self.assertIsNotNone(failure, name)
            self.assertFalse(engine.document_valid, name)
            self.assertEqual(engine.confirmed, (), name)
            self.assertEqual(failure.document_id, engine.document_id, name)
            for result in delivered:
                self.assertEqual(result.confirmation, DOCUMENT_FAILED, name)
                self.assertEqual(result.document_id, failure.document_id,
                                 name)
            if failure.issued:
                self.assertEqual(
                    failure.issued,
                    tuple((r.node_id, r.query, r.expanded_name)
                          for r in delivered), name)

    def test_independent_documents_do_not_contaminate(self):
        bad = document_mode()
        good = document_mode()
        bad_results = bad.feed(b'<r><x/></r>')
        good_results = good.feed(b'<r><x/><x/></r>')
        with self.assertRaises(DocumentFailure):
            bad.feed(b'<broken')
        self.assertEqual(good.finish(), [])
        self.assertNotEqual(bad.document_id, good.document_id)
        self.assertTrue(all(r.confirmation == DOCUMENT_FAILED
                            for r in bad_results))
        self.assertTrue(all(r.confirmation == DOCUMENT_CONFIRMED
                            for r in good_results))
        self.assertEqual({r.document_id for r in bad_results},
                         {bad.document_id})
        self.assertEqual({r.document_id for r in good_results},
                         {good.document_id})
        self.assertEqual(len(good.confirmed), len(good_results))

    def test_repeated_finish_cannot_confirm_twice(self):
        engine = document_mode()
        out = engine.feed(b'<r><x/></r>')
        self.assertEqual(engine.finish(), [])
        confirmed = engine.confirmed
        for _ in range(3):
            with self.assertRaises(ValueError):
                engine.finish()
        self.assertEqual(engine.confirmed, confirmed)
        self.assertEqual([r.confirmation for r in out], [DOCUMENT_CONFIRMED])
        self.assertEqual(engine.results.delivered, 1)

    def test_feed_after_finish_rejected(self):
        engine = document_mode()
        engine.feed(b'<r><x/></r>')
        engine.finish()
        with self.assertRaises(ValueError):
            engine.feed(b'')

    def test_empty_feed_before_finish_is_harmless(self):
        engine = document_mode()
        delivered = engine.feed(b'<r><x/></r>')
        self.assertEqual(engine.feed(b''), [])
        self.assertFalse(engine.document_valid)
        engine.finish()
        self.assertEqual([r.confirmation for r in delivered],
                         [DOCUMENT_CONFIRMED])


class CallerHandlingMustNotChangeValidity(unittest.TestCase):
    def test_deferred_reading_is_settled(self):
        engine = document_mode()
        batches = [engine.feed(b'<r><x/>'), engine.feed(b'<x/></r>')]
        self.assertEqual(engine.finish(), [])
        for batch in batches:
            self.assertEqual([r.confirmation for r in batch],
                             [DOCUMENT_CONFIRMED])
        self.assertEqual(len(engine.confirmed), 2)

    def test_released_handles_do_not_affect_outcome(self):
        engine = document_mode()
        count = 0
        for chunk in (b'<r><x/>', b'<x/>', b'<x/></r>'):
            count += len(engine.feed(chunk))
        self.assertEqual(count, 3)
        self.assertEqual(engine.finish(), [])
        self.assertEqual(len(engine.confirmed), 3)
        self.assertTrue(engine.document_valid)

    def test_partial_handles_retained_across_finish(self):
        engine = document_mode()
        first = engine.feed(b'<r><x/>')
        second = engine.feed(b'<x/></r>')
        engine.finish()
        kept = first[0]
        self.assertEqual(kept.confirmation, DOCUMENT_CONFIRMED)
        self.assertEqual(second[0].confirmation, DOCUMENT_CONFIRMED)
        # A handle retained across the finish still carries the extracted
        # payload and can be compared by value with an equal result from an
        # independent run.
        other = document_mode()
        twin = other.feed(b'<r><x/></r>')[0]
        other.finish()
        self.assertEqual(kept, twin)
        self.assertEqual(ET.fromstring(kept.xml).tag, 'x')

    def test_late_handle_after_failure_reports_failure(self):
        engine = document_mode()
        batch = engine.feed(b'<r><x/>')
        with self.assertRaises(DocumentFailure) as caught:
            engine.feed(b'</bad>')
        self.assertEqual(batch[0].confirmation, DOCUMENT_FAILED)
        self.assertEqual(batch[0].document_id, caught.exception.document_id)
        # Handles are still readable after the engine was discarded.
        del engine
        self.assertEqual(batch[0].confirmation, DOCUMENT_FAILED)
        self.assertEqual(ET.fromstring(batch[0].xml).tag, 'x')


if __name__ == '__main__':
    unittest.main()
