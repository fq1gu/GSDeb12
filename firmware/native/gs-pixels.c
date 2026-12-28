#include <stdint.h>
#include <arm_neon.h>
void opaque(uint32_t *p,unsigned n){
 uint32x4_t alpha=vdupq_n_u32(0xff000000u);
 while(n>=4){
  vst1q_u32(p,vorrq_u32(vld1q_u32(p),alpha));
  p+=4;n-=4;
 }
 while(n--)*p++|=0xff000000u;
}

/* The display has a fixed 1024-pixel pitch. Only touch the dirty rectangle. */
void paint_landscape(uint32_t *dst,const uint32_t *src,unsigned x,unsigned y,
                     unsigned w,unsigned h,unsigned reverse){
 if(x>=1024 || y>=600 || !w || !h || w>1024-x || h>600-y)return;
 const uint32x4_t alpha=vdupq_n_u32(0xff000000u);
 for(unsigned row=0; row<h; ++row){
  uint32_t *out=dst+(reverse?(599-y-row)*1024+1024-x-w:(y+row)*1024+x);
  unsigned i=0;
  if(reverse){
   for(;i+4<=w;i+=4){
    uint32x4_t p=vrev64q_u32(vorrq_u32(vld1q_u32(src+i),alpha));
    vst1q_u32(out+w-i-4,vextq_u32(p,p,2));
   }
   for(;i<w;++i)out[w-1-i]=src[i]|0xff000000u;
  }else{
   for(;i+4<=w;i+=4)vst1q_u32(out+i,vorrq_u32(vld1q_u32(src+i),alpha));
   for(;i<w;++i)out[i]=src[i]|0xff000000u;
  }
  src+=w;
 }
}
