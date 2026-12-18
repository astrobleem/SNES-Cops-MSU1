// COPS video encoder. The only mutable data belongs to one call.
// Work in display RGB (0..255) and measure against the actual SNES colors.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <numeric>
#include <vector>

namespace {
using u8 = std::uint8_t;
using u16 = std::uint16_t;
constexpr int T = 640, N = 64, K = 8, C = 15, Limit = 512;
constexpr int Infinity = std::numeric_limits<int>::max();
struct Color { int r,g,b; };

int component(int c) { return (c*31 + 127)/255; }
int expand(int x) { return (x << 3) | (x >> 2); }
int word(Color x) { return component(x.r) | component(x.g)<<5 | component(x.b)<<10; }
Color discrete(Color c) {
    return {expand(component(c.r)),expand(component(c.g)),expand(component(c.b))};
}
int sq(int x) { return x*x; }
int loss(Color a, Color b) {
    return 4*sq(a.r-b.r) + 6*sq(a.g-b.g) + 3*sq(a.b-b.b);
}
struct Sum {
    int r=0,g=0,b=0,n=0;
    void add(Color c,int m=1) { r+=c.r*m; g+=c.g*m; b+=c.b*m; n+=m; }
    Color mean() const { return {(r+n/2)/n,(g+n/2)/n,(b+n/2)/n}; }
};
struct Bin {
    Sum sum;
    Color color;
    int count=0;
    int cost[K];
    u8 index[K];
};
struct Tile {
    u16 pixel[N];
    std::array<u8,N> pattern;
    int pal=0;
    int feature[4];
    int id=0, orient=0;
};
using Palette = std::array<Color,C>;

// Partition by mean RGB and contrast. A contrasting line and a flat gray
// field can need completely different palettes despite identical means.
void partition(Tile *tiles) {
    int order[T];
    std::iota(order,order+T,0);
    int weights[]={4,6,3,10};
    for(int groups=1;groups<K;groups*=2) {
        int size=T/groups;
        for(int lo=0;lo<T;lo+=size) {
            int axis=0;
            long long best=-1;
            for(int a=0;a<4;++a) {
                long long sum=0,squares=0;
                for(int j=lo;j<lo+size;++j) {
                    int v=tiles[order[j]].feature[a];
                    sum+=v; squares+=v*v;
                }
                auto spread=weights[a]*(size*squares-sum*sum);
                if (spread>best) { best=spread; axis=a; }
            }
            std::nth_element(order+lo,order+lo+size/2,order+lo+size,
                [&](int a,int b) {
                    int diff=tiles[a].feature[axis]-tiles[b].feature[axis];
                    return diff ? diff<0 : a<b;
                });
        }
    }
    for(int i=0;i<T;++i) tiles[order[i]].pal=i/(T/K);
}

int closest(Color c,const Palette& pal,int& dist) {
    int winner=0;
    dist=Infinity;
    for(int k=0;k<C;++k) {
        int e=loss(c,pal[k]);
        if(e<dist) { dist=e; winner=k; }
    }
    return winner;
}

// Deterministic weighted farthest-point seeds followed by Lloyd updates.
// Reserve index 0 in every subpalette, including for opaque black pixels.
void fit(std::vector<Bin*>& group,Palette& pal,bool seed) {
    if(group.empty()) return;
    if(group.size()<=C) {
        for(int k=0;k<C;++k) pal[k]=discrete(group[k%group.size()]->color);
        return;
    }
    if(seed) {
        Sum sum;
        for(auto b:group) sum.add(b->color,b->count);
        pal[0]=discrete(sum.mean());
        std::vector<int> nearest(group.size(),Infinity);
        for(int k=1;k<C;++k) {
            std::int64_t best=-1;
            for(size_t j=0;j<group.size();++j) {
                auto b=group[j];
                int d=nearest[j]=std::min(nearest[j],loss(b->color,pal[k-1]));
                auto merit=std::int64_t(d)*d*b->count;
                if(merit>best) { best=merit; pal[k]=discrete(b->color); }
            }
        }
    }
    for(int pass=0;pass<(seed?4:2);++pass) {
        Sum sums[C];
        for(auto b:group) {
            int d;
            int k=closest(b->color,pal,d);
            sums[k].add(b->color,b->count);
        }
        bool change=false;
        for(int k=0;k<C;++k) if(sums[k].n) {
            Color c=discrete(sums[k].mean());
            if(loss(c,pal[k])) { change=true; pal[k]=c; }
        }
        if(!change) break;
    }
}

void quantize(Tile *tiles, std::vector<Bin>& bins,Palette *pal) {
    partition(tiles);
    std::vector<Bin*> group;
    for(int pass=0;pass<3;++pass) {
        for(int p=0;p<K;++p) {
            group.clear();
            for(int i=0;i<T;++i) if(tiles[i].pal==p) {
                for(int j:tiles[i].pixel) {
                    Bin& b=bins[j];
                    if(!b.count++) group.push_back(&b);
                }
            }
            fit(group,pal[p],pass==0);
            for(auto b:group) b->count=0;
            for(auto& b:bins) b.index[p]=1+closest(b.color,pal[p],b.cost[p]);
        }
        bool change=false;
        for(int i=0;i<T;++i) {
            Tile& t=tiles[i];
            int costs[K]={};
            for(int j:t.pixel) for(int p=0;p<K;++p) costs[p]+=bins[j].cost[p];
            int pick=int(std::min_element(costs,costs+K)-costs);
            if(t.pal!=pick) { t.pal=pick; change=true; }
        }
        if(!change) break;
    }
    for(int i=0;i<T;++i) for(int j=0;j<N;++j) {
        Tile& t=tiles[i];
        t.pattern[j]=bins[t.pixel[j]].index[t.pal];
    }
}

constexpr int Flip[4]={0,7,56,63};
struct Pattern {
    int first,uses=1,id=0;
    bool keep=true;
};

// Exact reuse across palettes and horizontal/vertical reflections.
int identify(Tile *tiles, Pattern *patterns) {
    int count=0;
    int table[2048]={};
    for(int i=0;i<T;++i) {
        auto& t=tiles[i];
        // Hash invariant under both flips. Verify every byte on a match.
        unsigned hash=0;
        for(int y=0;y<4;++y) for(int x=0;x<4;++x) {
            int k=y*8+x;
            const auto& a=t.pattern;
            hash=hash*16777619u + a[k]+a[k^7]+a[k^56]+a[k^63];
        }
        int slot=(hash^(hash>>16))&2047;
        bool found=false;
        for(;table[slot];slot=(slot+1)&2047) {
            int id=table[slot]-1;
            auto& p=tiles[patterns[id].first].pattern;
            for(int f=0;f<4;++f) {
                int j=0;
                while(j<N && t.pattern[j]==p[j^Flip[f]]) ++j;
                if(j==N) {
                    t.id=id; t.orient=f; ++patterns[id].uses;
                    found=true; break;
                }
            }
            if(found) break;
        }
        if(!found) {
            table[slot]=count+1;
            patterns[count].first=i;
            t.id=count++;
        }
    }
    return count;
}

struct Image {
    std::int16_t r[N],g[N],b[N];
    void put(int j,Color c) { r[j]=c.r; g[j]=c.g; b[j]=c.b; }
};
int error(const Image& a,const Image& b,int flip) {
    int s=0;
    for(int j=0;j<N;++j) {
        int k=j^flip;
        s+=4*sq(a.r[j]-b.r[k])+6*sq(a.g[j]-b.g[k])+3*sq(a.b[j]-b.b[k]);
    }
    return s;
}
// Reserve room for solid patterns, one shared index per palette column at
// most. Rank only single-use tiles by their added error if flattened. Then
// search kept patterns near the source mean and check every flip, so a
// textured match can replace a flat fill whenever it reduces actual error.
struct Fallback {
    int cost, source, solid, pal;
};
void reduce(Tile *tiles,Pattern *patterns,int count,const std::vector<Bin>& bins,
           const Palette *pal) {
    if(count<=Limit) return;
    int solids[C+1];
    std::fill_n(solids,C+1,-1);
    int reserve=C;
    std::vector<Fallback> swaps;
    std::vector<Image> recon(T);
    int light[T];
    for(int i=0;i<T;++i) {
        auto& t=tiles[i];
        int sum=0;
        bool flat=true;
        for(int j=0;j<N;++j) {
            auto c=pal[t.pal][t.pattern[j]-1];
            recon[i].put(j,c);
            sum+=c.r+2*c.g+c.b;
            flat &= t.pattern[j]==t.pattern[0];
        }
        light[i]=sum;
        if(flat) {
            int k=t.pattern[0];
            if(solids[k]==-1) { solids[k]=t.id; --reserve; }
            continue;
        }
        if(patterns[t.id].uses>1) continue;
        Color mean{t.feature[0],t.feature[1],t.feature[2]};
        int p=0,idx=0,best=Infinity;
        for(int j=0;j<K;++j) {
            int d,k=closest(mean,pal[j],d);
            if(d<best) { best=d; idx=k; p=j; }
        }
        auto fill=pal[p][idx];
        int delta=0;
        for(int j=0;j<N;++j) {
            auto c=bins[t.pixel[j]].color;
            delta+=loss(c,fill)-loss(c,pal[t.pal][t.pattern[j]-1]);
        }
        swaps.push_back({delta,i,idx+1,p});
    }
    std::sort(swaps.begin(),swaps.end(),[](auto& a,auto& b) {
        return a.cost!=b.cost ? a.cost<b.cost : a.source<b.source;
    });
    int used=count;
    size_t dropped=0;
    int required[C+1]={};
    while(used+reserve>Limit) {
        auto s=swaps[dropped++];
        patterns[tiles[s.source].id].keep=false;
        --used;
        ++required[s.solid];
    }
    // Do not reserve columns which no replacement uses. This may recover
    // up to fourteen more tiles without changing the color fit.
    for(int k=1;k<=C;++k) if(!required[k] && solids[k]<0) --reserve;
    while(used+reserve<Limit && dropped) {
        auto s=swaps[--dropped];
        patterns[tiles[s.source].id].keep=true;
        ++used;
        if(!--required[s.solid] && solids[s.solid]<0) --reserve;
    }
    int order[T],n=0;
    for(int j=0;j<T;++j) if(patterns[tiles[j].id].keep) order[n++]=j;
    std::sort(order,order+n,[&](int i,int j) {
        return light[i]!=light[j] ? light[i]<light[j] : i<j;
    });
    for(size_t l=0;l<dropped;++l) {
        auto s=swaps[l];
        int i=s.source;
        auto& t=tiles[i];
        Image src;
        int target=0;
        for(int j=0;j<N;++j) {
            auto c=bins[t.pixel[j]].color;
            src.put(j,c);
            target+=c.r+2*c.g+c.b;
        }
        int best=s.cost+error(src,recon[i],0),winner=-1,orient=0;
        int mid=int(std::lower_bound(order,order+n,target,[&](int j,int a) {
            return light[j]<a;
        })-order);
        for(int z=std::max(mid-8,0);z<std::min(mid+8,n);++z) {
            int j=order[z];
            Color a{t.feature[0],t.feature[1],t.feature[2]};
            auto& b=tiles[j];
            Color m{b.feature[0],b.feature[1],b.feature[2]};
            if(loss(a,m)*N>best+N*1024) continue;
            for(int f=0;f<4;++f) {
                int cost=error(src,recon[j],Flip[f]);
                if(cost<best) { best=cost; winner=j; orient=f; }
            }
        }
        if(winner>=0) {
            auto& u=tiles[winner];
            t.id=u.id; t.pal=u.pal; t.orient=u.orient^orient;
        } else {
            if(solids[s.solid]<0) {
                patterns[t.id].keep=true;
                t.pattern.fill(u8(s.solid));
                solids[s.solid]=t.id;
            }
            t.id=solids[s.solid]; t.pal=s.pal; t.orient=0;
        }
    }
}
void pack(const Tile& t,u8 *out) {
    for(int y=0;y<8;++y) for(int plane=0;plane<4;++plane) {
        int bits=0;
        for(int x=0;x<8;++x) bits=bits*2+((t.pattern[8*y+x]>>plane)&1);
        out[16*(plane/2)+2*y+(plane%2)]=u8(bits);
    }
}
void store(u8 *out,int value) { out[0]=u8(value); out[1]=u8(value>>8); }
} // namespace

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

extern "C" EXPORT int encode_snes(const u8 *rgb,u8 *tilesOut,u8 *mapOut,u8 *palOut) {
    try {
        std::vector<Bin> bins;
        bins.reserve(2048);
        std::vector<int> numbers(32768,-1);
        std::vector<Tile> tiles(T);
        Palette pal[K]={};
        for(int i=0;i<T;++i) {
            auto& t=tiles[i];
            Sum sum;
            int luma=0,energy=0;
            for(int j=0;j<N;++j) {
                int addr=3*((i/32*8+j/8)*256+(i%32)*8+j%8);
                Color c{rgb[addr],rgb[addr+1],rgb[addr+2]};
                int& id=numbers[word(c)];
                if(id<0) { id=int(bins.size()); bins.emplace_back(); }
                bins[id].sum.add(c);
                t.pixel[j]=u16(id);
                sum.add(c);
                int y=(c.r+2*c.g+c.b)/4;
                luma+=y; energy+=y*y;
            }
            auto mean=sum.mean();
            t.feature[0]=mean.r; t.feature[1]=mean.g; t.feature[2]=mean.b;
            t.feature[3]=int(std::sqrt(double(energy*N-luma*luma))/N);
        }
        for(auto& b:bins) b.color=b.sum.mean();
        quantize(tiles.data(),bins,pal);
        Pattern patterns[T];
        int n=identify(tiles.data(),patterns);
        reduce(tiles.data(),patterns,n,bins,pal);
        int len=0;
        for(int j=0;j<n;++j) if(patterns[j].keep) {
            if(len>=Limit) return -1;
            patterns[j].id=len;
            pack(tiles[patterns[j].first],tilesOut+32*len++);
        }
        for(int i=0;i<T;++i) {
            auto& t=tiles[i];
            store(mapOut+i*2,patterns[t.id].id | t.pal<<10 | t.orient<<14);
        }
        for(int p=0;p<K;++p) {
            store(palOut+p*32,0);
            for(int j=0;j<C;++j) store(palOut+p*32+2*(j+1),word(pal[p][j]));
        }
        return len;
    } catch (...) {
        return -2;
    }
}
