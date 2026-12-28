#include <stdio.h>
#include <unistd.h>
#include <dlfcn.h>
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#define GET(h,f) __typeof__(&f) f##_p=dlsym(h,#f);if(!f##_p){puts(#f);return 1;}
#define CHECK(x) if(!(x)){printf("failed %s %x\n",#x,eglGetError_p());return 2;}
int main(){
 setbuf(stdout,0);alarm(10);
 void *e=dlopen("libEGL_mali.so",RTLD_NOW);
 if(!e){puts(dlerror());return 1;}
 void *g=dlopen("libGLESv2_mali.so",RTLD_NOW);
 if(!g){puts(dlerror());return 1;}
 GET(e,eglGetError);GET(e,eglGetDisplay);GET(e,eglInitialize);GET(e,eglChooseConfig);GET(e,eglCreateContext);GET(e,eglCreatePbufferSurface);GET(e,eglMakeCurrent);
 GET(g,glGetString);GET(g,glClearColor);GET(g,glClear);GET(g,glReadPixels);GET(g,glGetError);
 EGLDisplay d=eglGetDisplay_p(EGL_DEFAULT_DISPLAY);
 CHECK(d);int a,b,n;CHECK(eglInitialize_p(d,&a,&b));printf("EGL %d.%d\n",a,b);
 EGLConfig cfg;int attr[]={EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
 CHECK(eglChooseConfig_p(d,attr,&cfg,1,&n)&&n);
 int size[]={EGL_WIDTH,64,EGL_HEIGHT,64,EGL_NONE},v[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
 EGLSurface s=eglCreatePbufferSurface_p(d,cfg,size);CHECK(s);
 EGLContext c=eglCreateContext_p(d,cfg,0,v);CHECK(c);
 CHECK(eglMakeCurrent_p(d,s,s,c));
 printf("%s %s\n",glGetString_p(GL_RENDERER),glGetString_p(GL_VERSION));
 unsigned char p[4]={0};
 GET(g,glCreateProgram);GET(g,glCreateShader);GET(g,glShaderSource);GET(g,glCompileShader);
 GET(g,glAttachShader);GET(g,glLinkProgram);GET(g,glBindAttribLocation);GET(g,glUseProgram);
 GET(g,glVertexAttribPointer);GET(g,glEnableVertexAttribArray);GET(g,glDrawArrays);
 const char *vert="attribute vec2 pos;void main(){gl_Position=vec4(pos,0.,1.);}";
 const char *frag="precision mediump float;void main(){gl_FragColor=vec4(0.,1.,0.,1.);}";
 GLuint pr=glCreateProgram_p(),vs=glCreateShader_p(GL_VERTEX_SHADER),fs=glCreateShader_p(GL_FRAGMENT_SHADER);
 glShaderSource_p(vs,1,&vert,0);glShaderSource_p(fs,1,&frag,0);
 glCompileShader_p(vs);glCompileShader_p(fs);glAttachShader_p(pr,vs);glAttachShader_p(pr,fs);
 glBindAttribLocation_p(pr,0,"pos");glLinkProgram_p(pr);glUseProgram_p(pr);
 const GLfloat tri[]={-0.8f,-0.8f,0.8f,-0.8f,0.f,0.8f};
 glVertexAttribPointer_p(0,2,GL_FLOAT,0,0,tri);glEnableVertexAttribArray_p(0);
 glClearColor_p(1,0,1,1);glClear_p(GL_COLOR_BUFFER_BIT);glDrawArrays_p(GL_TRIANGLES,0,3);glReadPixels_p(1,1,1,1,GL_RGBA,GL_UNSIGNED_BYTE,p);
 printf("pixel %u %u %u error %x\n",p[0],p[1],p[2],glGetError_p());
 unsigned char q[4]={0};
 glReadPixels_p(32,32,1,1,GL_RGBA,GL_UNSIGNED_BYTE,q);
 printf("shader %u %u %u\n",q[0],q[1],q[2]);
 return !(q[0]==0&&q[1]==255&&q[2]==0&&p[0]==255&&p[1]==0&&p[2]==255);
}
