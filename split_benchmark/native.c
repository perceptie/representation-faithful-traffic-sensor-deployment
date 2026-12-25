#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

/* Indexed binary heap. Decrease-key leaves at most one heap entry per vertex. */
static void swap(int *h, int *pos, int a, int b) {
    int v=h[a]; h[a]=h[b]; h[b]=v; pos[h[a]]=a; pos[h[b]]=b;
}

int shortest(int n,const int *off,const int *adj,const double *length,int s,int t,
             double limit,int *walk,double *value) {
    int *mem=malloc((size_t)n*4*sizeof(int));
    double *dist=malloc((size_t)n*sizeof(double));
    if(!mem || !dist){free(mem); free(dist); return -1;}
    int *parent=mem,*heap=mem+n,*pos=mem+2*n;
    for(int i=0;i<n;i++){dist[i]=INFINITY; pos[i]=-1;}
    int size=1, count=0; heap[0]=s; pos[s]=0; dist[s]=0;
    while(size){
        int u=heap[0]; swap(heap,pos,0,--size); pos[u]=-1;
        for(int i=0, child; (child=2*i+1)<size; i=child){
            if(child+1<size && dist[heap[child+1]]<dist[heap[child]]) child++;
            if(dist[heap[i]]<=dist[heap[child]])break;
            swap(heap,pos,i,child);
        }
        if(dist[u]>=limit)break;
        if(u==t){
            *value=dist[u];
            for(;;u=parent[u]){walk[count++]=u; if(u==s)break;}
            break;
        }
        for(int k=off[u];k<off[u+1];k++){
            int v=adj[k]; double cost=dist[u]+length[v];
            if(cost>=dist[v] || cost>=limit)continue;
            dist[v]=cost; parent[v]=u; int i=pos[v];
            if(i<0){i=size++; heap[i]=v; pos[v]=i;}
            while(i>0){int p=(i-1)/2; if(dist[heap[p]]<=cost)break; swap(heap,pos,p,i); i=p;}
        }
    }
    free(mem); free(dist); return count;
}

typedef struct {int v,next; int64_t cap;} Arc;
static void add(Arc *edge,int *head,int *k,int u,int v,int64_t cap){
    edge[*k]=(Arc){v,head[u],cap}; head[u]=(*k)++;
    edge[*k]=(Arc){u,head[v],0}; head[v]=(*k)++;
}

/* Integral split capacities, reverse arcs and a residual reachability certificate. */
int split_flow(int n,const int *off,const int *adj,const int64_t *cap,int s,int t,
               int64_t inf,int *cut,int64_t *value){
    int size=2*n, count=0, k=0; int64_t flow=0;
    int *mem=malloc((size_t)3*size*sizeof(int));
    Arc *edge=malloc((size_t)2*(off[n]+n)*sizeof(Arc));
    if(!mem || !edge){free(mem); free(edge);return -1;}
    int *head=mem,*parent=mem+size,*queue=mem+2*size;
    for(int i=0;i<size;i++)head[i]=-1;
    for(int u=0;u<n;u++){
        add(edge,head,&k,2*u,2*u+1,cap[u]);
        for(int j=off[u];j<off[u+1];j++)add(edge,head,&k,2*u+1,2*adj[j],inf);
    }
    int source=2*s,sink=2*t+1;
    while(flow<inf){
        for(int i=0;i<size;i++)parent[i]=-1;
        int end=1; queue[0]=source; parent[source]=-2;
        for(int i=0;i<end && parent[sink]==-1;i++){
            int u=queue[i];
            for(int a=head[u];a!=-1;a=edge[a].next){
                int v=edge[a].v;
                if(parent[v]!=-1 || !edge[a].cap)continue;
                parent[v]=a;queue[end++]=v;
            }
        }
        if(parent[sink]==-1){
            for(int u=0;u<n;u++)if(cap[u]>0 && parent[2*u]!=-1 && parent[2*u+1]==-1)cut[count++]=u;
            break;
        }
        int64_t aug=inf-flow;
        for(int v=sink;v!=source;){int a=parent[v];if(edge[a].cap<aug)aug=edge[a].cap;v=edge[a^1].v;}
        for(int v=sink;v!=source;){int a=parent[v];edge[a].cap-=aug;edge[a^1].cap+=aug;v=edge[a^1].v;}
        flow+=aug;
    }
    free(mem);free(edge); *value=flow;return count;
}
