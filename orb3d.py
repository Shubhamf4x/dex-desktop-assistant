import moderngl as gl
from PIL import Image

VERT = """
#version 330
uniform float t,energy,talking;
uniform int kind;
out float intensity;
out float across;
out float warmth;
const float pi=3.14159265;
const float tau=6.28318531;
float h(float x){return fract(sin(x*37.17+21.3)*9758.34);}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
vec3 path(float u,float i){
    float a=tau*u;
    float j=h(i);
    vec3 p;
    if(kind==0){

        float lat=(i/109.-.5)*pi;
        float k=lat+.17*sin(a*3.+t*1.6+lat*4.)+.13*cos(a*2.-t+lat*3.);
        float rad=.79+.055*sin(3.*a+k*4.+t*2.)+.044*cos(5.*a-k*6.-t*1.7);
        rad+=energy*(.10+.078*sin(a*8.+lat*9.+t*5.));
        p=rad*vec3(cos(k)*cos(a),sin(k),cos(k)*sin(a));
        p.xz=rot(t*.72+p.y*1.5)*p.xz;
        p.yz=rot(.52*sin(t*.77)+.36)*p.yz;
        p.xy=rot(t*.22)*p.xy;
    }else if(kind==1){

        float group=floor(i/9.);
        float seed=h(group+9.);
        float sweep=.35+.54*seed;
        a=tau*(sweep*u+seed*5.)+t*(.62+seed*.86)*(.82+.56*cos(group*2.));
        float r=.91+.24*seed+.008*mod(i,9.)+.04*energy;
        p=vec3(cos(a)*r,sin(a)*r,.023*sin(5.*a+i*.2+t));
        p.xz=rot(.78+group*.38+.30*sin(t*.6+group))*p.xz;
        p.xy=rot(group*1.9+t*.32+.49*sin(group+t*.5))*p.xy;
        p.yz=rot(.35*sin(.7*t))*p.yz;
    }else if(kind==2){
        float r=.29+.095*j+energy*(.055+.12*talking);
        p=r*vec3(cos(a),sin(a),.25*sin(3.*a+t*2.+i));
        p.xz=rot(i*2.31+t*1.8)*p.xz;
        p.xy=rot(i*.75-t*1.14)*p.xy;
    }else{
        float seed=h(i+53.);
        a=t*(.15+.38*j)+tau*seed;
        float radius=.72+.63*h(i+21.)+.04*sin(3.*a+t)+energy*.11;
        p=vec3(radius*cos(a),radius*sin(a),.02*sin(i+a));
        p.yz=rot(.2*sin(t*.8)+.35*h(i+32.)+.72)*p.yz;
        p.xz=rot(t*.25+sin(i)*.55)*p.xz;
        p.xy=rot(.45*sin(t*.6)+2.4*floor(j*3.))*p.xy;
    }
    return p;
}
vec2 project(vec3 p){ return p.xy*2.96/(4.1-p.z); }
void main(){
    float i=float(gl_InstanceID);
    float u=floor(float(gl_VertexID)*.5)/220.;
    float seed=h(i);
    vec3 p=path(u,i);
    float z=p.z;
    vec2 pos=project(p);
    float depth=smoothstep(-1.2,1.15,z);
    float behind=smoothstep(-.45,.2,z);
    float cover=mix(1.,behind,1.-smoothstep(.43,.61,length(pos)));
    across=mod(float(gl_VertexID),2.)*2.-1.;
    warmth=depth;
    if(kind==3){
        gl_PointSize=(1.6+4.2*pow(seed,8.))*(.64+depth);
        intensity=(.11+.75*pow(seed,4.))*cover*(.18+.82*depth)*(.66+.34*sin(t*3.+i));
    }else{
        vec2 dir=normalize(project(path(u+.001,i))-pos);
        float width=.0023;
        if(kind==0){
            intensity=(.055+.25*pow(seed,4.))*(.16+.84*behind);
            intensity*=.6+.4*cos(22.*u+t*2.+.12*i);
            width=.0028+.0017*seed;
        }else if(kind==1){
            width=.002+.0025*depth+.002*pow(u,20.);
            intensity=(.07+.68*pow(u,3.)+2.*pow(u,80.))*cover*(.19+.81*depth);
            intensity*=mod(i,9.)==4.?1.45:.32;
        }else{
            intensity=.14+.08*seed;
            width=.003+.002*seed;
        }
        pos+=vec2(-dir.y,dir.x)*across*width;
    }
    gl_Position=vec4(pos,0.,1.);
}
"""
FRAG = """
#version 330
in float intensity,across,warmth;
uniform int kind;
out vec4 color;
void main(){
    float d=kind==3 ? length(gl_PointCoord*2.-1.) : abs(across);
    float a=intensity*(1.-smoothstep(.0,1.,d));
    color=vec4(a,a*warmth,0.,1.);
}
"""
QUAD = """
#version 330
out vec2 uv;
void main(){
    uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(uv*2.-1.,0.,1.);
}
"""
FINAL = """
#version 330
uniform sampler2D field;
uniform float t,energy,talking;
in vec2 uv;
out vec4 color;
void main(){
    vec2 p=2.*uv-1.;
    float r=length(p);
    vec2 raw=textureLod(field,uv,0.).rg;
    float halo=0.;
    for(int i=1;i<=6;i++){
        halo+=textureLod(field,uv,float(i)).r*(.49-.04*float(i));
    }
    float e=energy*(1.+.42*talking);
    float hot=exp(-r*(7.4-2.*e))*(1.7+.32*cos(3.*t)+e*3.);
    float light=raw.r*1.53+halo*.83+hot;
    light+=.085*exp(-3.*r*r)+.024*exp(-abs(p.y)*125.)*exp(-r*4.);
    light*=1.+e*.47;
    vec3 base=vec3(6.,6.,8.)/255.;
    vec3 tint=vec3(1.66,.55+raw.g*.10,.067+.055*talking);
    vec3 rgb=1.-exp(-light*tint);
    rgb.b+=.54*smoothstep(1.7,6.,light);
    rgb.g+=.07*smoothstep(1.,3.,light);
    color=vec4(base+rgb*(1.-smoothstep(.9,1.,r)),1.);
}
"""


class Orbit:
    def __init__(self):
        self.ctx = c = gl.create_standalone_context(require=330)
        self.geometry = c.program(vertex_shader=VERT, fragment_shader=FRAG)
        self.post = c.program(vertex_shader=QUAD, fragment_shader=FINAL)
        self.mesh = c.vertex_array(self.geometry, [])
        self.quad = c.vertex_array(self.post, [])
        self.texture = c.texture((768, 768), 2, dtype="f2")
        self.texture.repeat_x = self.texture.repeat_y = False
        self.scene = c.framebuffer([self.texture])
        self.output = None
        self.size = 0

    def frame(self, size, t, energy, speaking):
        c = self.ctx
        if self.size != size:
            if self.output:
                self.output.release()
                self.buffer.release()
            self.buffer = c.renderbuffer((size, size), components=4)
            self.output = c.framebuffer([self.buffer])
            self.size = size
        self.scene.use()
        self.scene.clear()
        c.enable_only(gl.BLEND | gl.PROGRAM_POINT_SIZE)
        c.blend_func = (gl.ONE, gl.ONE)
        for shader in (self.geometry, self.post):
            shader["t"].value = t
            shader["energy"].value = energy
            shader["talking"].value = float(speaking)
        for kind, count in enumerate([110, 63, 60, 5400]):
            self.geometry["kind"].value = kind
            if kind == 3:
                self.mesh.render(gl.POINTS, vertices=1, instances=count)
            else:
                self.mesh.render(gl.TRIANGLE_STRIP, vertices=442, instances=count)
        self.texture.build_mipmaps(max_level=6)
        self.texture.use(0)
        self.output.use()
        c.enable_only(gl.NOTHING)
        self.quad.render(gl.TRIANGLES, vertices=3)
        return Image.frombytes("RGB", (size, size), self.output.read(components=3, alignment=1))
