"""Result candidates, ordered delivery and document-level confirmation.

There are two delivery protocols, selected by :class:`xmlstream.Engine`:

``subtree``
    Historical behaviour.  A selected subtree is delivered as soon as its
    element closed and all earlier candidates were delivered.  Its
    ``confirmation`` is ``subtree_closed`` and says nothing about the rest of
    the document.

``document``
    Delivery is still streaming, but a delivered result is explicitly
    ``document_pending`` and carries the identity of the document it belongs
    to.  Only a successful end-of-input validation settles those results as
    ``document_confirmed``; a malformed, truncated or otherwise rejected
    document settles them as ``document_failed`` (including results drained
    late, after the document has already settled).  The payload is never
    copied for confirmation and the engine keeps no strong reference to it
    after delivery, so a caller may release or retain results freely without
    changing the document outcome.
"""
from array import array
from collections import deque

SUBTREE_CLOSED = 'subtree_closed'
DOCUMENT_PENDING = 'document_pending'
DOCUMENT_CONFIRMED = 'document_confirmed'
DOCUMENT_FAILED = 'document_failed'


class DocumentState:
    """Shared, constant-size confirmation state for one document.

    Every Result holds a reference to the state of its own document instead of
    being tracked individually.  Settling a document is therefore a single
    field write, cannot duplicate or reorder results, and does not depend on
    whether a caller kept a handle, released it early or reads late.
    """
    __slots__ = ('document_id', 'status')

    def __init__(self, document_id, status):
        self.document_id = document_id
        self.status = status


class Result:
    __slots__ = ('node_id', 'query', 'expanded_name', 'xml', '_state')

    def __init__(self, node_id, query, expanded_name, xml, state):
        self.node_id = node_id
        self.query = query
        self.expanded_name = expanded_name
        self.xml = xml
        self._state = state

    @property
    def confirmation(self):
        return self._state.status

    @property
    def document_id(self):
        return self._state.document_id

    def __eq__(self, other):
        if not isinstance(other, Result):
            return NotImplemented
        return (self.node_id, self.query, self.expanded_name, self.xml) == \
               (other.node_id, other.query, other.expanded_name, other.xml)

    def __hash__(self):
        return hash((self.node_id, self.query, self.expanded_name, self.xml))

    def __repr__(self):
        return ('Result(node_id=%r, query=%r, expanded_name=%r, xml=%r, '
                'confirmation=%r, document_id=%r)' %
                (self.node_id, self.query, self.expanded_name, self.xml,
                 self.confirmation, self.document_id))


class Receipts:
    """Compact, payload-free ordered identity of every delivered result.

    Three fixed-width ``array('i')`` columns (node id, interned query index,
    interned expanded-name index) plus the small intern tables record order and
    identity.  Closing a 20000-result document therefore keeps no per-result
    Python object and no payload; tuples are materialized only by
    :meth:`as_list` when the caller asks for the confirmed trace.
    """
    __slots__ = ('_nodes', '_qindex', '_nindex', '_queries', '_names', '_name_ids')

    def __init__(self):
        self._nodes = array('i')
        self._qindex = array('i')
        self._nindex = array('i')
        self._queries = []
        self._names = []
        self._name_ids = {}

    def __len__(self):
        return len(self._nodes)

    def add(self, node_id, query, expanded_name):
        name_ids = self._name_ids
        index = name_ids.get(expanded_name)
        if index is None:
            index = name_ids[expanded_name] = len(self._names)
            self._names.append(expanded_name)
        if self._queries and self._queries[-1] == query:
            qindex = len(self._queries) - 1
        else:
            try:
                qindex = self._queries.index(query)
            except ValueError:
                qindex = len(self._queries)
                self._queries.append(query)
        self._nodes.append(node_id)
        self._qindex.append(qindex)
        self._nindex.append(index)

    def as_list(self):
        queries, names = self._queries, self._names
        return [(self._nodes[i], queries[self._qindex[i]],
                 names[self._nindex[i]]) for i in range(len(self._nodes))]


class Results:
    def __init__(self, document_id=0, document_mode=False):
        self.document_mode = document_mode
        # Shared, constant-size state for this document.  Every delivered
        # Result references it, so settling the document needs no per-result
        # bookkeeping and no payload copy.
        self.state = DocumentState(document_id,
                                   DOCUMENT_PENDING if document_mode
                                   else SUBTREE_CLOSED)
        # Candidates are queued in node-start order.  ``closed`` holds the
        # serialized payload of a selected root until all queries for it were
        # handed out; together with ``remaining`` it also implements the rule
        # that an open ancestor blocks later, already closed descendants.
        self.pending = deque()
        self.closed = {}
        self.remaining = {}
        self.delivered = 0
        self.receipts = Receipts()

    def candidate(self, frame, queries):
        self.remaining[frame.node_id] = len(queries)
        for query in queries:
            self.pending.append((frame, query))

    def close(self, node_id, xml):
        if node_id in self.remaining:
            self.closed[node_id] = xml

    def drain(self):
        out = []
        while self.pending and self.pending[0][0].node_id in self.closed:
            frame, query = self.pending.popleft()
            result = Result(frame.node_id, query, frame.name,
                            self.closed[frame.node_id], self.state)
            out.append(result)
            if self.document_mode:
                self.delivered += 1
                self.receipts.add(frame.node_id, query, frame.name)
            self.remaining[frame.node_id] -= 1
            if not self.remaining[frame.node_id]:
                del self.remaining[frame.node_id]
                del self.closed[frame.node_id]
        return out

    def confirm(self):
        self.settle(DOCUMENT_CONFIRMED)

    def fail(self):
        self.settle(DOCUMENT_FAILED)

    def settle(self, status):
        self.state.status = status

    def abort(self):
        self.pending.clear()
        self.closed.clear()
        self.remaining.clear()
