// Five stereo peaking filters at 48 kHz. Direct form II transposed.
// Each band also has a unity-gain bandpass for the live level meter.
typedef struct {
    float b0,b1,b2,a1,a2,probe;
    float z[2][2],m[2],peak;
} Band;

__declspec(dllexport) void process(Band *bands, float *samples, int frames) {
    for (int i=0; i<5; ++i) {
        Band *b = &bands[i];
        b->peak *= 0.78f;
        for (int j=0; j<frames*2; ++j) {
            float x=samples[j], *z=b->z[j&1];
            float y=x*b->b0+z[0];
            z[0]=x*b->b1-y*b->a1+z[1];
            z[1]=x*b->b2-y*b->a2;
            samples[j]=y;
            if (j&1) {
                float mono=(samples[j-1]+y)*0.5f;
                float out=mono*b->probe+b->m[0];
                b->m[0]=b->m[1]-out*b->a1;
                b->m[1]=-mono*b->probe-out*b->a2;
                if (out<0) out=-out;
                if (out>b->peak) b->peak=out;
            }
        }
    }
    for (int i=0; i<frames*2; ++i) {
        if (samples[i]>1) samples[i]=1;
        if (samples[i]<-1) samples[i]=-1;
    }
}
int _fltused = 0;
