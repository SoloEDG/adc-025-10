"""Incremental XML selection with explicit result confirmation modes.

Two delivery protocols are available:

``subtree`` (default, historical)
    Each selected subtree is delivered once locally closed, with
    ``confirmation == 'subtree_closed'``.  Nothing is claimed about the rest
    of the document; a later parse error leaves those results with their
    local confirmation only.

``document``
    Selected subtrees are still delivered incrementally, but every delivered
    result is ``document_pending`` and carries the ``document_id`` of the
    input it came from.  Only a successful ``finish()`` (end of input plus
    complete XML validation) turns them into ``document_confirmed``.  A
    malformed or truncated tail, or a rejected external-resource declaration,
    turns them into ``document_failed`` and raises :class:`DocumentFailure`,
    which carries the document id and the ordered identities of everything
    already delivered.  Confirmation never re-reads the source and never
    copies payloads.
"""
import itertools
import threading

from .lexer import Lexer
from .namespaces import Namespaces
from .structure import Structure
from .query import compile_query
from .matching import matches
from .retention import Retention
from .results import (Results, Result, DocumentState, SUBTREE_CLOSED,
                      DOCUMENT_PENDING, DOCUMENT_CONFIRMED, DOCUMENT_FAILED)

__all__ = ['Engine', 'Result', 'DocumentFailure', 'SUBTREE_CLOSED',
           'DOCUMENT_PENDING', 'DOCUMENT_CONFIRMED', 'DOCUMENT_FAILED']

DOCUMENT_MODES = ('document', 'whole', 'whole_document', 'confirm')
SUBTREE_MODES = ('subtree', 'local', 'subtree_closed')
_DOCUMENT_IDS = itertools.count(1)
_ID_LOCK = threading.Lock()


class DocumentFailure(ValueError):
    """Terminal rejection of one document.

    ``document_id`` identifies the rejected input; ``issued`` is the ordered
    ``(node_id, query, expanded_name)`` record of every result handed to the
    caller before the failure.  It is materialized lazily from a compact
    payload-free trace, so rejecting a document with many results does not
    allocate per-result tuples on the tail path.  Result objects (including
    handles read later) report ``document_failed`` for this document.
    """
    def __init__(self, message, document_id, mode, receipts):
        super().__init__(message)
        self.document_id = document_id
        self.document_state = DOCUMENT_FAILED
        self.mode = mode
        self._receipts = receipts

    @property
    def issued(self):
        receipts = self._receipts
        return tuple(receipts.as_list()) if receipts is not None else ()


class Engine:
    def __init__(self, queries, bindings=None, mode=None, *,
                 document_mode=None, confirmation_mode=None,
                 confirmation=None):
        """Create an engine.

        ``mode`` is ``'subtree'`` (default) or ``'document'``.  For
        convenience ``document_mode=True``, ``confirmation_mode='document'``
        and ``confirmation='document'`` are accepted aliases; supplying more
        than one with conflicting values is an error.
        """
        requested = []
        if mode is not None:
            requested.append(mode)
        if document_mode is not None:
            requested.append('document' if document_mode else 'subtree')
        if confirmation_mode is not None:
            requested.append(confirmation_mode)
        if confirmation is not None:
            requested.append(confirmation)
        if not requested:
            selected = 'subtree'
        elif all(value == requested[0] for value in requested):
            selected = requested[0]
        else:
            raise ValueError('conflicting result modes: %r' % (requested,))
        if selected in SUBTREE_MODES:
            self.mode = 'subtree'
        elif selected in DOCUMENT_MODES:
            self.mode = 'document'
        else:
            raise ValueError('unknown result mode: %r' % (selected,))
        if not queries:
            raise ValueError('queries required')
        self.document_mode = self.mode == 'document'
        self.queries = tuple(compile_query(k, v, dict(bindings or {}))
                             for k, v in queries.items())
        if self.document_mode:
            with _ID_LOCK:
                self.document_id = next(_DOCUMENT_IDS)
        else:
            self.document_id = 0
        self.namespaces = Namespaces()
        self.structure = Structure()
        self.retention = Retention()
        self.results = Results(self.document_id, self.document_mode)
        self.document_valid = False
        self.failure = None
        # ``finished`` blocks a second finish; ``terminal``/``aborted`` mark a
        # settled document (validated or rejected).  Each state has one path
        # into it, so no input can produce a second generation of results.
        self.terminal = False
        self.finished = False
        self.aborted = False
        self.lexer = Lexer(self._start, self._end, self.retention.text)

    def _start(self, raw, attrs):
        # A document that already reached a terminal state (failed midway or
        # validated end of input) cannot accept further structure.  Expat never
        # reports new elements after ``finish``, but guard explicitly so no
        # post-terminal event can create a second generation of results.
        if self.aborted or self.terminal:
            return
        self.namespaces.enter(attrs)
        frame = self.structure.enter(raw, attrs, self.namespaces)
        qs = [q.identity for q in self.queries
              if matches(q, self.structure.stack)]
        if qs:
            self.results.candidate(frame, qs)
        self.retention.start(frame, attrs, self.namespaces.current, bool(qs))

    def _end(self, raw):
        frame = self.structure.exit(raw)
        payload = self.retention.end(frame)
        if payload is not None:
            self.results.close(frame.node_id, payload)
        self.namespaces.exit()

    def _fail(self, error):
        self.failure = error
        self.aborted = True
        # Settling is one shared status write: already delivered results,
        # results drained late and results the caller released all observe the
        # same document identity and failure.  Undelivered payloads are freed.
        # In local mode results keep their historical ``subtree_closed``
        # confirmation, which was never a whole-document claim.
        if self.document_mode:
            self.results.fail()
        self.results.abort()
        self.retention.abort()
        self.structure.stack.clear()
        self.namespaces.reset()
        raise DocumentFailure(str(error), self.document_id, self.mode,
                              self.results.receipts if self.document_mode
                              else None) from error

    def feed(self, chunk):
        """Consume the next input bytes; return newly deliverable results."""
        if not isinstance(chunk, bytes):
            raise TypeError('feed requires bytes')
        if self.aborted or self.terminal or self.finished:
            raise ValueError('terminal parser')
        try:
            self.lexer.feed(chunk)
        except Exception as error:
            self._fail(error)
        return self.results.drain()

    def finish(self):
        """End input, validate the whole document and settle results.

        Only a successful call makes results persistent (``document_valid``
        and, in document mode, ``document_confirmed``).  A second call raises
        and cannot confirm again.
        """
        if self.aborted or self.terminal or self.finished:
            raise ValueError('finish already called')
        self.finished = True
        try:
            self.lexer.feed(b'', True)
        except Exception as error:
            self._fail(error)
        self.document_valid = True
        self.terminal = True
        if self.document_mode:
            self.results.confirm()
        return self.results.drain()

    @property
    def confirmed(self):
        """Ordered identities confirmed by a successful document finish."""
        if not (self.document_mode and self.document_valid):
            return ()
        return self.results.receipts.as_list()
