/* Optional C backend for the same ordered BFS / 0-1 BFS as abstract_graph.py. */
#include <stdint.h>
#include <stdlib.h>

int pace_path(int n, const int *offset, const int *edges,
              const int *label_offset, const int *labels,
              const uint8_t *blocked, const uint8_t *domain, const uint8_t *allowed,
              int source, int target, int weighted, int *walk) {
    if (blocked[source] || blocked[target] || (domain && (!domain[source] || !domain[target])))
        return 0;
    /* Each settled vertex scans its outgoing arcs once. Every enqueue after
       the first is charged to a scanned arc, including stale deque entries. */
    size_t cap = (size_t)offset[n] + 2;
    int *queue = malloc(cap * sizeof(int));
    int *parent = malloc((size_t)n * sizeof(int));
    int *dist = weighted ? malloc((size_t)n * sizeof(int)) : NULL;
    uint8_t *seen = calloc((size_t)n, 1);
    int count = 0;
    if (!queue || !parent || !seen || (weighted && !dist)) {
        count = -1;
        goto done;
    }
    if (weighted) {
        for (int v = 0; v < n; ++v) dist[v] = n + 1;
        dist[source] = 0;
    } else seen[source] = 1;
    size_t head = 0, tail = 1;
    queue[0] = source;
    while (head != tail) {
        int u = queue[head++];
        if (head == cap) head = 0;
        if (u == target) {
            for (;;) {
                walk[count++] = u;
                if (u == source) break;
                u = parent[u];
            }
            break;
        }
        if (weighted) {
            if (seen[u]) continue;
            seen[u] = 1;
        }
        for (int k = offset[u]; k < offset[u+1]; ++k) {
            int v = edges[k];
            if (seen[v] || blocked[v] || (domain && !domain[v])) continue;
            int lo = label_offset[v], hi = label_offset[v+1];
            if (allowed && lo != hi) {
                int j = lo;
                while (j < hi && allowed[labels[j]]) ++j;
                if (j != hi) continue;
            }
            if (weighted) {
                int dv = dist[u] + (hi != lo);
                if (dv >= dist[v]) continue;
                dist[v] = dv;
                if (hi == lo) {
                    parent[v] = u;
                    if (!head) head = cap;
                    queue[--head] = v;
                    continue;
                }
            } else seen[v] = 1;
            parent[v] = u;
            queue[tail++] = v;
            if (tail == cap) tail = 0;
        }
    }
done:
    free(seen); free(dist); free(parent); free(queue);
    return count;
}
