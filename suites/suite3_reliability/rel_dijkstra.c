#include <stdlib.h>
#include <math.h>

/* Indexed heap with a secondary, nonnegative metric to diversify equally
   violated paths. The secondary length never changes the primary optimum. */
struct label { double weight; int extra; };
static int less(struct label a, struct label b) {
    return a.weight < b.weight || (a.weight == b.weight && a.extra < b.extra);
}
static void swap(int *heap, int *pos, int i, int j) {
    int v = heap[i];
    heap[i] = heap[j]; heap[j] = v;
    pos[heap[i]] = i; pos[heap[j]] = j;
}
int rel_shortest(int n, const int *off, const int *adj, const double *w,
                 const int *secondary, int s, int t, double upper,
                 int *walk, double *value) {
    int *work = malloc((size_t)n * 3 * sizeof(*work));
    struct label *d = malloc((size_t)n * sizeof(*d));
    if (!work || !d) { free(work); free(d); return -1; }
    int *heap = work, *pos = work+n, *pred = work+2*n;
    for (int v=0; v<n; ++v) { pos[v]=-1; d[v]=(struct label){INFINITY,0}; }
    int size=1, length=0; heap[0]=s; pos[s]=0;
    d[s]=(struct label){w[s],0}; *value=INFINITY;
    while (size) {
        int u=heap[0];
        swap(heap,pos,0,--size); pos[u]=-1;
        for (int i=0,j; (j=2*i+1)<size; i=j) {
            if (j+1<size && less(d[heap[j+1]],d[heap[j]])) ++j;
            if (!less(d[heap[j]], d[heap[i]])) break;
            swap(heap,pos,i,j);
        }
        if (d[u].weight>=upper) break;
        if (u==t) {
            *value=d[u].weight;
            for (;;) { walk[length++]=u; if (u==s) break; u=pred[u]; }
            break;
        }
        for (int k=off[u]; k<off[u+1]; ++k) {
            int v=adj[k];
            struct label z={d[u].weight+w[v],d[u].extra+secondary[v]+1};
            if (z.weight>=upper || !less(z,d[v])) continue;
            d[v]=z; pred[v]=u;
            int i=pos[v];
            if (i<0) { i=size++; heap[i]=v; pos[v]=i; }
            while (i) {
                int p=(i-1)/2;
                if (!less(z,d[heap[p]])) break;
                swap(heap,pos,i,p); i=p;
            }
        }
    }
    free(work); free(d); return length;
}

