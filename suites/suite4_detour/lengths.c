/* Integer-mm shortest paths, optionally layered by collected integer read score. */
#include <stdint.h>
#include <stdlib.h>
#include <limits.h>
#define INF ((int64_t)1<<60)
typedef struct {int *h,*pos,n; int64_t *d;} Heap;
static void place(Heap *q,int i,int v){q->h[i]=v;q->pos[v]=i;}
static void push(Heap *q,int v){
    int i=q->pos[v];
    if(i<0)i=q->n++;
    while(i){int j=(i-1)/2,p=q->h[j];if(q->d[p]<=q->d[v])break;place(q,i,p);i=j;}
    place(q,i,v);
}
static int pop(Heap *q){
    int res=q->h[0],v=q->h[--q->n],i=0;
    while(2*i+1<q->n){
        int j=2*i+1;
        if(j+1<q->n && q->d[q->h[j+1]]<q->d[q->h[j]])j++;
        if(q->d[v]<=q->d[q->h[j]])break;
        place(q,i,q->h[j]);i=j;
    }
    if(q->n)place(q,i,v);
    q->pos[res]=-2;return res;
}
/* Return a surviving path in reverse order. A negative target fills all distances
   for the ordinary single-layer case. A rev lower bound is optional. */
int search(int n,const int *off,const int *end,const int64_t *w,int s,int t,
           int64_t limit,const unsigned char *ban,const unsigned char *charge,
           int layers,const int64_t *rev,int *out,int64_t *all){
    if(layers<1 || n<=0 || layers>INT_MAX/n)return -1;
    int N=n*layers, answer=0;
    if(ban[s] || (t>=0 && ban[t]) || charge[s]>=layers)return 0;
    int *h=malloc((size_t)N*sizeof(int)),*pos=malloc((size_t)N*sizeof(int)),*prev=malloc((size_t)N*sizeof(int));
    int64_t *dist=malloc((size_t)N*sizeof(int64_t));
    if(!h || !pos || !prev || !dist){answer=-1;goto cleanup;}
    Heap q={h,pos,0,dist};
    for(int i=0;i<N;i++){pos[i]=-1;dist[i]=INF;}
    int start=s+n*charge[s];dist[start]=0;prev[start]=-1;push(&q,start);
    while(q.n){
        int id=pop(&q),u=id%n,score=id/n;
        if(u==t){for(int k=id;k>=0;k=prev[k])out[answer++]=k%n;break;}
        for(int j=off[u];j<off[u+1];j++){
            int v=end[j],sc=score+charge[v];
            if(ban[v]||sc>=layers)continue;
            int64_t nd=dist[id]+w[j];
            if(nd>limit || (rev && rev[v]>limit-nd))continue;
            int z=v+n*sc;
            if(nd>=dist[z])continue;
            /* Any no-longer prefix of lower charge also dominates this prefix. */
            int dominated=0;
            for(int k=0;k<sc;k++)if(dist[k*n+v]<=nd){dominated=1;break;}
            if(dominated)continue;
            dist[z]=nd;prev[z]=id;push(&q,z);
        }
    }
    if(all)for(int i=0;i<n;i++)all[i]=dist[i];
cleanup:
    free(h);free(pos);free(prev);free(dist);return answer;
}

