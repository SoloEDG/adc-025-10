"""Whole-document confirmation verification on an 8 MiB / 20000-result load.

Compares the ``document`` confirmation mode with the reference protocol that
caches the complete document and extracts only at the end, both for a normally
terminated document and for documents whose last byte(s) make the input
malformed.

Measured per round with :mod:`tracemalloc` (never process RSS):

* peak traced allocation of the streamed run while *retaining* every delivered
  payload, plus confirmation bookkeeping and the driver's current input block;
* peak traced allocation of the reference run that caches the whole document
  bytes and then parses/extracts it;
* time from delivery of the last input byte to confirmation (successful
  ``finish``) or rejection, versus the same document's full validation
  reference.

The script exits non-zero if an invalid input ever produced a confirmed
result, if any streamed peak exceeded the reference peak, if the decision took
longer than full validation, if confirmation consumed bytes the caller did not
supply, or if confirmed identities/order differed from full extraction.
"""
import json
import statistics
import sys
import time
import tracemalloc
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from xmlstream import Engine, DocumentFailure  # noqa: E402

ITEMS = 20000
ROUNDS = 5
PAD = 390  # fixture lands just above 8 MiB
TARGET_BYTES = 8 * 1024 * 1024


def blocks(bad_tail=None):
    yield b'<r xmlns:n="urn:n">'
    for i in range(ITEMS):
        yield ('<n:item id="%d"><v>%s</v></n:item>' % (i, 'x' * PAD)).encode()
    yield b'</r>'
    if bad_tail is not None:
        yield bad_tail


def reference_round():
    """Cache the full document, then validate and extract it."""
    tracemalloc.start()
    started = time.perf_counter()
    cached = b''.join(blocks())
    root = ET.fromstring(cached)
    found = root.findall('{urn:n}item')
    elapsed = time.perf_counter() - started
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert len(found) == ITEMS
    return {'peak': peak, 'seconds': elapsed, 'cached': len(cached)}


def stream_round(bad_tail=None):
    """Document mode with every payload retained, as an undrained downstream."""
    engine = Engine({'q': '//n:item'}, {'n': 'urn:n'}, mode='document')
    held = []
    delivered = 0
    sent = 0
    tracemalloc.start()
    last_byte_time = None
    failure = None
    failure_at = None
    for block in blocks(bad_tail):
        sent += len(block)
        try:
            for result in engine.feed(block):
                held.append(result)
                delivered += 1
        except DocumentFailure as error:
            failure = error
            failure_at = time.perf_counter()
            break
        last_byte_time = time.perf_counter()
    if failure is None:
        try:
            for result in engine.finish():
                held.append(result)
                delivered += 1
        except DocumentFailure as error:
            failure = error
            failure_at = time.perf_counter()
    decided = failure_at if failure_at is not None else time.perf_counter()
    tail = decided - last_byte_time
    peak = tracemalloc.get_traced_memory()[1]
    states = {}
    for result in held:
        states[result.confirmation] = states.get(result.confirmation, 0) + 1
    confirmed = len(engine.confirmed)
    tracemalloc.stop()
    return {
        'ok': failure is None,
        'document_valid': engine.document_valid,
        'delivered': delivered,
        'retained': len(held),
        'sent': sent,
        'peak': peak,
        'tail_seconds': tail,
        'states': states,
        'confirmed': confirmed,
        'document_id': engine.document_id,
        'failure_document_id': failure.document_id if failure else None,
        'failure_issued': [list(x) for x in failure.issued] if failure else [],
        'held_document_ids': sorted({r.document_id for r in held}),
        'consumed_bytes': engine.lexer.bytes_received,
    }


def extraction_order():
    """Identity/order of a full extraction of the same document."""
    root = ET.fromstring(b''.join(blocks()))
    return [(2 + 2 * index, 'q', ('urn:n', 'item'))
            for index in range(ITEMS)], len(root.findall('{urn:n}item'))


def reference_tail_seconds():
    """Full validation reference for the last-byte-to-decision bound."""
    runs = []
    for _ in range(ROUNDS):
        cached = b''.join(blocks())
        started = time.perf_counter()
        ET.fromstring(cached)
        runs.append(time.perf_counter() - started)
    return statistics.median(runs)


def main():
    sizes = [reference_round() for _ in range(ROUNDS)]
    size = sizes[0]['cached']
    if not TARGET_BYTES <= size < TARGET_BYTES + 1024 * 1024:
        raise SystemExit('fixture is %d bytes, expected about 8 MiB' % size)
    expected_order, expected_count = extraction_order()

    valid_rounds = [stream_round() for _ in range(ROUNDS)]
    invalid_rounds = [stream_round(bad_tail=b'<') for _ in range(ROUNDS)]
    junk_rounds = [stream_round(bad_tail=b'junk') for _ in range(ROUNDS)]
    full_validation = reference_tail_seconds()

    problems = []
    for run in valid_rounds + invalid_rounds + junk_rounds:
        if run['consumed_bytes'] != run['sent']:
            problems.append('engine consumed bytes it was not given')
    for run in valid_rounds:
        if not run['ok'] or not run['document_valid']:
            problems.append('valid document rejected')
        if run['states'] != {'document_confirmed': ITEMS}:
            problems.append('valid document states %r' % run['states'])
        if run['confirmed'] != ITEMS:
            problems.append('confirmed identity count %d' % run['confirmed'])
    if expected_count != ITEMS:
        problems.append('reference extraction count mismatch')
    for run in invalid_rounds + junk_rounds:
        if run['ok'] or run['document_valid']:
            problems.append('invalid document accepted')
        if run['confirmed']:
            problems.append('invalid document confirmed %d results'
                            % run['confirmed'])
        if 'document_confirmed' in run['states']:
            problems.append('invalid document produced a confirmed state')
        if run['failure_document_id'] != run['document_id']:
            problems.append('failure identity does not match the input')
        if run['held_document_ids'] != [run['document_id']]:
            problems.append('pending results carry a foreign document id')
        if run['failure_issued'] and \
                run['failure_issued'] != [list(x) for x in expected_order[:len(run['failure_issued'])]]:
            problems.append('failure identity order differs from extraction')

    confirmed_order = valid_rounds[0]['confirmed'] and expected_order
    if confirmed_order:
        # Compare identity/order through the engine directly (the round above
        # only reports counts).
        check = Engine({'q': '//n:item'}, {'n': 'urn:n'}, mode='document')
        for block in blocks():
            check.feed(block)
        check.finish()
        if check.confirmed != expected_order:
            problems.append('confirmed identity/order differs from extraction')

    streaming_peak = max(run['peak'] for run in valid_rounds)
    reference_peak = max(run['peak'] for run in sizes)
    if streaming_peak > reference_peak:
        problems.append('streaming peak %d exceeds reference %d'
                        % (streaming_peak, reference_peak))

    tail = max(run['tail_seconds'] for run in valid_rounds)
    invalid_tail = max(run['tail_seconds'] for run in invalid_rounds
                       + junk_rounds)
    if tail > full_validation:
        problems.append('confirmation tail %.6fs exceeds full validation '
                        '%.6fs' % (tail, full_validation))
    if invalid_tail > full_validation:
        problems.append('rejection tail %.6fs exceeds full validation %.6fs'
                        % (invalid_tail, full_validation))

    report = {
        'fixture_bytes': size,
        'items': ITEMS,
        'rounds': ROUNDS,
        'reference': {
            'peak_max': reference_peak,
            'peak_rounds': [run['peak'] for run in sizes],
            'full_validation_median_seconds': full_validation,
        },
        'document_mode_valid': {
            'peak_max': streaming_peak,
            'peak_rounds': [run['peak'] for run in valid_rounds],
            'tail_max_seconds': tail,
            'tail_rounds': [run['tail_seconds'] for run in valid_rounds],
            'retained_results': valid_rounds[0]['retained'],
            'confirmed': valid_rounds[0]['confirmed'],
        },
        'document_mode_invalid': [
            {'tail': name, 'peak': run['peak'],
             'delivered': run['delivered'], 'states': run['states'],
             'failure_issued': len(run['failure_issued']),
             'document_id': run['document_id'],
             'tail_seconds': run['tail_seconds']}
            for name, run in (('truncated', invalid_rounds[0]),
                              ('junk', junk_rounds[0]))
        ],
        'problems': problems,
    }
    print(json.dumps(report, indent=2))
    if problems:
        raise SystemExit('verification failed')
    print('verification passed', file=sys.stderr)


if __name__ == '__main__':
    main()
