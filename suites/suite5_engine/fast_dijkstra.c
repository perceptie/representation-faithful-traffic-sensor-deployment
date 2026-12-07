#include <math.h>
#include <stdint.h>
#include <stdlib.h>

/* Queries are grouped by source. Every s-t path lies inside its OD envelope,
   so the full shared graph yields the same s-t paths as the envelope view. */
static void swap(int *heap, int *position, int i, int j) {
    int a = heap[i], b = heap[j];
    heap[i] = b; heap[j] = a; position[a] = j; position[b] = i;
}

int separate(int n, int sites, const int *offset, const int *edges,
             const int *owners_at, const int *owners, const double *weights, const double *physical,
             double eps, double limit, int nq, const int *source, const int *target,
             int *rows, int *sizes, int *repeat, double *values, int *violated) {
    int *buf = malloc((size_t)(5*n + sites)*sizeof(int));
    double *num = malloc((size_t)2*n*sizeof(double));
    if (!buf || !num) { free(buf); free(num); return -1; }
    int *parent=buf, *heap=buf+n, *pos=buf+2*n, *needed=buf+3*n, *done=buf+4*n;
    int *stamp=buf+5*n;
    double *length=num, *dist=num+n;
    for (int a=0; a<sites; a++) stamp[a]=-1;
    for (int v=0; v<n; v++) {
        length[v] = owners_at[v]<owners_at[v+1] ? eps : 0;
        for (int j=owners_at[v]; j<owners_at[v+1]; j++) length[v]+=weights[owners[j]];
    }
    for (int first=0; first<nq;) {
        int end=first+1, s=source[first], pending=0, size=1;
        while(end<nq && source[end]==s) end++;
        for(int v=0; v<n; v++) { dist[v]=INFINITY; pos[v]=-1; needed[v]=done[v]=0; }
        for(int i=first; i<end; i++) if(!needed[target[i]]) { needed[target[i]]=1; pending++; }
        heap[0]=s; pos[s]=0; dist[s]=0;
        while(size && pending) {
            int u=heap[0];
            swap(heap,pos,0,--size); pos[u]=-1;
            for(int j=0, child; (child=2*j+1)<size; j=child) {
                if(child+1<size && dist[heap[child+1]]<dist[heap[child]]) child++;
                if(dist[heap[j]]<=dist[heap[child]]) break;
                swap(heap,pos,j,child);
            }
            done[u]=1;
            if(needed[u] && --pending==0) break;
            for(int j=offset[u]; j<offset[u+1]; j++) {
                int v=edges[j];
                double cost=dist[u]+length[v];
                if(cost>=dist[v] || cost>=limit) continue;
                dist[v]=cost; parent[v]=u;
                int k=pos[v];
                if(k<0) { k=size++; heap[k]=v; pos[v]=k; }
                while(k>0) {
                    int up=(k-1)/2;
                    if(dist[heap[up]]<=cost) break;
                    swap(heap,pos,up,k); k=up;
                }
            }
        }
        for(int i=first; i<end; i++) {
            double mass=0; int t=target[i]; violated[i]=0; sizes[i]=0; repeat[i]=0; values[i]=INFINITY;
            if(!done[t]) continue;
            values[i]=dist[t];
            for(int v=t;; v=parent[v]) {
                for(int j=owners_at[v]; j<owners_at[v+1]; j++) {
                    int a=owners[j];
                    if(stamp[a]==i) repeat[i]=1;
                    else { stamp[a]=i; mass+=physical[a]; rows[(size_t)i*sites+sizes[i]++]=a; }
                }
                if(v==s) break;
            }
            violated[i] = mass < 1.0-1e-4;
        }
        first=end;
    }
    free(num); free(buf); return 0;
}
