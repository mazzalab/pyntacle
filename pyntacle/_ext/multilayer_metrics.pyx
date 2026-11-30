# cython: boundscheck=False, wraparound=False, language_level=3, cdivision=True
"""Physical-node distances on a multilayer network and the key-player dF built on them.

The supra-graph has L*n vertices: replica l of node i is vertex l*n + i. The
caller (pyntacle/multilayer/distance.py) builds its edge list: the layer edges
with their lengths, plus an edge of length c between the replicas of every node
when changing layer is allowed.

The distance between two physical nodes p and q is the shortest path from any
replica of p to any replica of q. One Dijkstra seeded with all L replicas of p
at distance 0 gives it for every q at once: n searches instead of L*n.
Removing a node removes all of its replicas.
"""
from cython.parallel import parallel, prange, threadid
from cython.cimports.libc.stdlib cimport malloc, free
from cython.cimports.libc.string cimport memset
from libc.math cimport INFINITY, isinf, fabs, fmax

import numpy as np

from . cimport utils

cdef extern from *:
    """
    #ifdef _OPENMP
    #define PYNTACLE_OPENMP 1
    #else
    #define PYNTACLE_OPENMP 0
    #endif
    """
    int PYNTACLE_OPENMP

OPENMP = bool(PYNTACLE_OPENMP)


cdef inline void _swap(int* heap, int* pos, int a, int b) noexcept nogil:
    cdef int va = heap[a]
    cdef int vb = heap[b]
    heap[a] = vb
    heap[b] = va
    pos[vb] = a
    pos[va] = b


cdef inline void _up(int* heap, int* pos, double* dist, int idx) noexcept nogil:
    cdef int parent
    while idx > 0:
        parent = (idx - 1) // 2
        if dist[heap[parent]] <= dist[heap[idx]]:
            break
        _swap(heap, pos, parent, idx)
        idx = parent


cdef inline void _down(int* heap, int* pos, double* dist, int idx, int size) noexcept nogil:
    cdef int left, right, smallest
    while True:
        left = 2 * idx + 1
        right = left + 1
        smallest = idx
        if left < size and dist[heap[left]] < dist[heap[smallest]]:
            smallest = left
        if right < size and dist[heap[right]] < dist[heap[smallest]]:
            smallest = right
        if smallest == idx:
            break
        _swap(heap, pos, smallest, idx)
        idx = smallest


cdef void physical_row(utils.CSR* g, int src, int n, int L, char* removed,
                       double* dist, int* heap, int* pos, double* row) noexcept nogil:
    """row[q] = distance from physical node src to physical node q (INFINITY if
    unreachable). `removed` flags PHYSICAL nodes; dist/heap/pos have L*n cells."""
    cdef int N = g.n
    cdef int i, v, u, e, l, size = 0
    cdef double nd

    for i from 0 <= i < N:
        dist[i] = INFINITY
        pos[i] = -1
    for i from 0 <= i < n:
        row[i] = INFINITY
    if removed[src]:
        return

    for l from 0 <= l < L:
        v = l * n + src
        dist[v] = 0.
        heap[size] = v
        pos[v] = size
        size += 1

    while size > 0:
        v = heap[0]
        pos[v] = -1
        size -= 1
        if size > 0:
            heap[0] = heap[size]
            pos[heap[0]] = 0
            _down(heap, pos, dist, 0, size)
        if dist[v] < row[v % n]:
            row[v % n] = dist[v]
        for e from g.indptr[v] <= e < g.indptr[v + 1]:
            u = g.indices[e]
            if removed[u % n]:
                continue
            nd = dist[v] + g.w[e]
            if nd < dist[u]:
                dist[u] = nd
                if pos[u] == -1:
                    heap[size] = u
                    pos[u] = size
                    size += 1
                    _up(heap, pos, dist, size - 1)
                else:
                    _up(heap, pos, dist, pos[u])


cdef struct Work:
    double* dist
    int* heap
    int* pos
    double* row
    char* removed
    int* kset


cdef Work* work_alloc(int n, int L, int k) noexcept nogil:
    cdef Work* w = <Work*> malloc(sizeof(Work))
    if w == NULL:
        return NULL
    w.dist = <double*> malloc((<size_t> L) * n * sizeof(double))
    w.heap = <int*> malloc((<size_t> L) * n * sizeof(int))
    w.pos = <int*> malloc((<size_t> L) * n * sizeof(int))
    w.row = <double*> malloc(n * sizeof(double))
    w.removed = <char*> malloc(n * sizeof(char))
    w.kset = <int*> malloc((k if k > 0 else 1) * sizeof(int))
    if (w.dist == NULL or w.heap == NULL or w.pos == NULL or w.row == NULL
            or w.removed == NULL or w.kset == NULL):
        work_free(w)
        return NULL
    return w


cdef void work_free(Work* w) noexcept nogil:
    if w == NULL:
        return
    free(w.dist)
    free(w.heap)
    free(w.pos)
    free(w.row)
    free(w.removed)
    free(w.kset)
    free(w)


cdef double df_removed(utils.CSR* g, int n, int L, int k, Work* w) noexcept nogil:
    """Distance fragmentation of the physical nodes left after removing w.removed
    (k of them): 1 - sum over unordered pairs of 2/d / ((n-k)(n-k-1)).
    Unreachable pairs add nothing."""
    cdef int p, q
    cdef double s = 0.
    cdef double d
    cdef double denom = (<double> (n - k)) * ((n - k) - 1)
    if denom <= 0.:
        return 0.
    for p from 0 <= p < n:
        if w.removed[p]:
            continue
        physical_row(g, p, n, L, w.removed, w.dist, w.heap, w.pos, w.row)
        for q from p + 1 <= q < n:
            if w.removed[q]:
                continue
            d = w.row[q]
            if not isinf(d) and d > 0.:
                s += 1. / d
    return 1. - 2. * s / denom


cdef utils.CSR* _csr(int[:, :] edges, double[:] w, int N) except NULL:
    cdef utils.CSR* g = utils.csr_from_edges(edges, w, N)
    if g == NULL:
        raise MemoryError("cannot build the CSR view of the supra-graph")
    return g


def ml_distances(int[:, :] edges, double[:] w, int n, int L, int num_threads=1):
    """(n, n) physical distances; inf where unreachable, 0 on the diagonal."""
    cdef utils.CSR* g = _csr(edges, w, L * n)
    out = np.empty((n, n), dtype=np.float64)
    cdef double[:, ::1] D = out
    cdef int p, q
    cdef Work* wk
    cdef int* failed = <int*> malloc(sizeof(int))
    if failed == NULL:
        utils.csr_free(g)
        raise MemoryError("cannot allocate the worker failure flag")
    failed[0] = 0
    try:
        with nogil, parallel(num_threads=num_threads):
            wk = work_alloc(n, L, 0)
            if wk == NULL:
                failed[0] = 1
            else:
                memset(wk.removed, 0, n * sizeof(char))
                for p in prange(n, schedule="dynamic"):
                    physical_row(g, p, n, L, wk.removed, wk.dist, wk.heap, wk.pos, wk.row)
                    for q from 0 <= q < n:
                        D[p, q] = wk.row[q]
            work_free(wk)
        if failed[0]:
            raise MemoryError("a worker thread could not allocate its traversal buffers")
    finally:
        free(failed)
        utils.csr_free(g)
    return out


def ml_df_sets(int[:, :] edges, double[:] w, int n, int L, int[:, :] sets, int num_threads=1):
    """dF of the physical nodes left after removing each row of `sets`."""
    cdef utils.CSR* g = _csr(edges, w, L * n)
    cdef int m = sets.shape[0]
    cdef int k = sets.shape[1]
    out = np.empty(m, dtype=np.float64)
    cdef double[::1] res = out
    cdef int s, j
    cdef Work* wk
    cdef int* failed = <int*> malloc(sizeof(int))
    if failed == NULL:
        utils.csr_free(g)
        raise MemoryError("cannot allocate the worker failure flag")
    failed[0] = 0
    try:
        with nogil, parallel(num_threads=num_threads):
            wk = work_alloc(n, L, k)
            if wk == NULL:
                failed[0] = 1
            else:
                for s in prange(m, schedule="dynamic"):
                    memset(wk.removed, 0, n * sizeof(char))
                    for j from 0 <= j < k:
                        wk.removed[sets[s, j]] = 1
                    res[s] = df_removed(g, n, L, k, wk)
            work_free(wk)
        if failed[0]:
            raise MemoryError("a worker thread could not allocate its traversal buffers")
    finally:
        free(failed)
        utils.csr_free(g)
    return out


def ml_df_bruteforce(int[:, :] edges, double[:] w, int n, int L, int k, long long comb_num,
                     int num_threads=1, int max_ties=100):
    """Every k-subset of the n physical nodes, scored by dF.

    Returns (tied_sets, n_optimal, best): up to max_ties index lists reaching the
    best score (1e-9 relative tolerance), and the exact number of them."""
    cdef utils.CSR* g = _csr(edges, w, L * n)
    cdef long long idx
    cdef int i, j, tid
    cdef double score, best, eps, max_score = 0.
    cdef long long total = 0
    cdef int n_collected = 0
    cdef Work* wk
    if max_ties < 1:
        max_ties = 1
    cdef double* cand = <double*> malloc(num_threads * sizeof(double))
    cdef long long* tie_buf = <long long*> malloc((<size_t> num_threads) * max_ties * sizeof(long long))
    cdef int* tie_count = <int*> malloc(num_threads * sizeof(int))
    cdef long long* tie_total = <long long*> malloc(num_threads * sizeof(long long))
    cdef int* failed = <int*> malloc(sizeof(int))
    cdef int* kset = NULL
    try:
        if cand == NULL or tie_buf == NULL or tie_count == NULL or tie_total == NULL or failed == NULL:
            raise MemoryError("cannot allocate the brute-force result buffers")
        failed[0] = 0
        for i in range(num_threads):
            cand[i] = 0.
            tie_count[i] = 0
            tie_total[i] = 0

        with nogil, parallel(num_threads=num_threads):
            wk = work_alloc(n, L, k)
            if wk == NULL:
                failed[0] = 1
            else:
                for idx in prange(comb_num, schedule="static"):
                    utils.index_to_combination(idx, n, k, wk.kset, NULL)
                    memset(wk.removed, 0, n * sizeof(char))
                    for j from 0 <= j < k:
                        wk.removed[wk.kset[j]] = 1
                    score = df_removed(g, n, L, k, wk)
                    tid = threadid()
                    best = cand[tid]
                    eps = 1e-9 * fmax(1., fabs(best))
                    if tie_count[tid] == 0 or score > best + eps:
                        cand[tid] = score
                        tie_buf[tid * max_ties] = idx
                        tie_count[tid] = 1
                        tie_total[tid] = 1
                    elif fabs(score - best) <= eps:
                        tie_total[tid] = tie_total[tid] + 1
                        if tie_count[tid] < max_ties:
                            tie_buf[tid * max_ties + tie_count[tid]] = idx
                            tie_count[tid] = tie_count[tid] + 1
            work_free(wk)
        if failed[0]:
            raise MemoryError("a worker thread could not allocate its traversal buffers")

        first = True
        for i in range(num_threads):
            if tie_count[i] > 0 and (first or cand[i] > max_score):
                max_score = cand[i]
                first = False
        eps = 1e-9 * fmax(1., fabs(max_score))
        collected = []
        for i in range(num_threads):
            if tie_count[i] > 0 and fabs(cand[i] - max_score) <= eps:
                total += tie_total[i]
                for j in range(tie_count[i]):
                    if n_collected < max_ties:
                        collected.append(tie_buf[<size_t> i * max_ties + j])
                        n_collected += 1
        collected.sort()
        kset = <int*> malloc(k * sizeof(int))
        if kset == NULL:
            raise MemoryError("cannot allocate the winning combination buffer")
        sets = []
        for idx in collected:
            utils.index_to_combination(idx, n, k, kset, NULL)
            sets.append([kset[j] for j in range(k)])
    finally:
        free(cand)
        free(tie_buf)
        free(tie_count)
        free(tie_total)
        free(failed)
        free(kset)
        utils.csr_free(g)
    return sets, total, max_score
