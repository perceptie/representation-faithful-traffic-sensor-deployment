#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {int v,next; double cap;} Arc;
static void add(Arc *edge,int *head,int *k,int u,int v,double cap){
    edge[*k]=(Arc){v,head[u],cap}; head[u]=(*k)++;
    edge[*k]=(Arc){u,head[v],0}; head[v]=(*k)++;
}

/* Floating-point split capacities, reverse arcs and a residual reachability certificate. */
int split_flow(int n,const int *off,const int *adj,const double *cap,int s,int t,
               double inf,int *cut,double *value){
    int size=2*n, count=0, k=0; double flow=0;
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
                if(parent[v]!=-1 || edge[a].cap <= 1e-12)continue;
                parent[v]=a;queue[end++]=v;
            }
        }
        if(parent[sink]==-1){
            for(int u=0;u<n;u++)if(cap[u]>0 && parent[2*u]!=-1 && parent[2*u+1]==-1)cut[count++]=u;
            break;
        }
        double aug=inf-flow;
        for(int v=sink;v!=source;){int a=parent[v];if(edge[a].cap<aug)aug=edge[a].cap;v=edge[a^1].v;}
        for(int v=sink;v!=source;){int a=parent[v];edge[a].cap-=aug;edge[a^1].cap+=aug;v=edge[a^1].v;}
        flow+=aug;
    }
    free(mem);free(edge); *value=flow;return count;
}
