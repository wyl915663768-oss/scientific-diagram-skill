#!/usr/bin/env python3
"""Export the actual final SVG, trying installed renderers without redrawing it.

Backends: CairoSVG, rsvg-convert, Inkscape, then LibreOffice+Poppler.
All requested artifacts are first generated in isolation; stale files cannot pass.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os, re, shutil, struct, subprocess, sys, tempfile, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
sys.dont_write_bytecode=True

def sha256(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def length_inches(value, fallback):
    if not value:return fallback/96
    m=re.fullmatch(r'\s*([\d.]+)\s*(mm|cm|in|pt|pc|px)?\s*',value)
    if not m:return fallback/96
    n=float(m[1]);return n*{'mm':1/25.4,'cm':10/25.4,'in':1,'pt':1/72,'pc':1/6,'px':1/96}[m[2] or 'px']
def svg_dimensions(path):
    root=ET.parse(path).getroot()
    if root.tag.rsplit('}',1)[-1]!='svg':raise ValueError('input is not SVG')
    v=[float(x) for x in re.split(r'[\s,]+',root.get('viewBox','').strip()) if x]
    vw,vh=(v[2],v[3]) if len(v)==4 else (1200,800)
    w,h=root.get('width'),root.get('height');a,b=length_inches(w,vw),length_inches(h,vh)
    if a<=0 or b<=0:raise ValueError('SVG dimensions must be positive')
    return a,b,bool(w and h and not w.endswith('%') and not h.endswith('%'))
def png_size(p):
    h=p.read_bytes()[:24]
    if len(h)!=24 or h[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('invalid real PNG output')
    return list(struct.unpack('>II',h[16:24]))
def candidates():
    out=[]
    if importlib.util.find_spec('cairosvg'):out.append('cairosvg')
    out += [x for x in ('rsvg-convert','inkscape') if shutil.which(x)]
    if (shutil.which('soffice') or shutil.which('libreoffice')) and shutil.which('pdftoppm') and shutil.which('pdfinfo'):out.append('libreoffice')
    return out

def export_all(source,out,formats,dpi=300,backend='auto'):
    source,out=Path(source).resolve(),Path(out).resolve();formats=list(dict.fromkeys(formats))
    w,h,physical=svg_dimensions(source)
    if dpi<72 or dpi>2400:raise ValueError('dpi must be 72..2400')
    width,height=round(w*dpi),round(h*dpi)
    if width*height>100_000_000:raise ValueError('requested raster exceeds 100M pixels')
    if any(f not in ('png','pdf','eps','tiff') for f in formats):raise ValueError('unsupported output format')
    out.parent.mkdir(parents=True,exist_ok=True)
    report={'schema':'svg-export/v2','status':'partial','input':str(source),'input_sha256':sha256(source),'requested_dpi':dpi,'size_inches':[w,h],'physical_size_declared':physical,'attempts':[],'outputs':{},'errors':[],'warnings':[]}
    if not physical:report['warnings'].append('SVG size inferred from CSS/viewBox; explicit physical dimensions recommended')
    for f in formats:
        dest=out.with_suffix('.'+f)
        if dest==source:raise ValueError('refusing to overwrite source SVG')
        dest.unlink(missing_ok=True)
    engines=candidates() if backend=='auto' else [backend]
    if not engines:report['errors'].append('No real SVG renderer available (CairoSVG/rsvg-convert/Inkscape/LibreOffice+Poppler)')
    for engine in engines:
        attempt={'backend':engine,'commands':[]};report['attempts'].append(attempt)
        try:
            with tempfile.TemporaryDirectory(prefix='figure-export-') as td:
                temp=Path(td);env=os.environ.copy();env['XDG_CACHE_HOME']=str(temp/'cache')
                def run(cmd):
                    r=subprocess.run(cmd,capture_output=True,text=True,timeout=90,env=env)
                    attempt['commands'].append({'argv':cmd,'exit_code':r.returncode,'stdout':r.stdout[-1000:],'stderr':r.stderr[-1500:]})
                    if r.returncode:raise RuntimeError(r.stderr.strip()[-500:] or 'command failed: '+cmd[0])
                    return r.stdout
                targets={f:temp/('figure.'+f) for f in formats}
                need_png='png' in formats or 'tiff' in formats
                png=temp/'figure.png';pdf=temp/'figure.pdf'
                if engine=='libreoffice':
                    office=shutil.which('soffice') or shutil.which('libreoffice')
                    if not office:raise RuntimeError('LibreOffice unavailable')
                    attempt['version']=run([office,'--version']).strip()
                    # Import with the real Draw SVG filter, then normalize its automatic
                    # 0.26mm page/frame expansion in a temporary editable ODG.
                    run([office,'-env:UserInstallation='+(temp/'profile').as_uri(),'--headless','--convert-to','odg','--outdir',str(temp),str(source)])
                    imported=temp/(source.stem+'.odg')
                    with zipfile.ZipFile(imported) as z: parts={n:z.read(n) for n in z.namelist()}
                    def adjust_page(m):
                        tag=m.group(0)
                        for key,val in [('fo:page-width',f'{w*2.54:.6f}cm'),('fo:page-height',f'{h*2.54:.6f}cm'),('fo:margin-top','0cm'),('fo:margin-bottom','0cm'),('fo:margin-left','0cm'),('fo:margin-right','0cm')]:
                            tag=re.sub(key+r'="[^"]*"',key+'="'+val+'"',tag)
                        return tag
                    styles=parts['styles.xml'].decode('utf-8')
                    parts['styles.xml']=re.sub(r'<style:page-layout-properties\b[^>]*>',adjust_page,styles).encode('utf-8')
                    def adjust_frame(m):
                        tag=m.group(0)
                        for key,val in [('svg:width',f'{w*2.54:.6f}cm'),('svg:height',f'{h*2.54:.6f}cm'),('svg:x','0cm'),('svg:y','0cm')]:
                            tag=re.sub(key+r'="[^"]*"',key+'="'+val+'"',tag)
                        return tag
                    content=parts['content.xml'].decode('utf-8')
                    parts['content.xml']=re.sub(r'<draw:frame\b[^>]*>',adjust_frame,content,count=1).encode('utf-8')
                    framed=temp/'framed.odg'
                    with zipfile.ZipFile(framed,'w',zipfile.ZIP_DEFLATED) as z:
                        for name,raw in parts.items(): z.writestr(name,raw,compress_type=zipfile.ZIP_STORED if name=='mimetype' else zipfile.ZIP_DEFLATED)
                    attempt['temporary_odg_size_normalized']=True
                    run([office,'-env:UserInstallation='+(temp/'profile').as_uri(),'--headless','--convert-to','pdf:draw_pdf_Export','--outdir',str(temp),str(framed)])
                    actual=temp/'framed.pdf'
                    if not actual.exists():raise RuntimeError('LibreOffice produced no PDF')
                    if actual!=pdf:shutil.copyfile(actual,pdf)
                    meta=run([shutil.which('pdfinfo') or 'pdfinfo',str(pdf)])
                    pages=re.search(r'^Pages:\s+(\d+)',meta,re.M)
                    size=re.search(r'^Page size:\s+([\d.]+) x ([\d.]+)',meta,re.M)
                    if not pages or int(pages[1])!=1:raise RuntimeError('expected one figure PDF page')
                    if not size or abs(float(size[1])-w*72)>0.5 or abs(float(size[2])-h*72)>0.5:raise RuntimeError('PDF physical page size differs from SVG')
                    attempt['pdf_size_points']=[float(size[1]),float(size[2])]
                    if need_png:run([shutil.which('pdftoppm') or 'pdftoppm','-singlefile','-png','-r',str(dpi),str(pdf),str(temp/'figure')])
                elif engine=='cairosvg':
                    import cairosvg
                    attempt['version']=cairosvg.__version__
                    if 'pdf' in formats:cairosvg.svg2pdf(url=str(source),write_to=str(pdf))
                    if need_png:cairosvg.svg2png(url=str(source),write_to=str(png),output_width=width,output_height=height)
                elif engine in ('rsvg-convert','inkscape'):
                    exe=shutil.which(engine)
                    if not exe:raise RuntimeError(engine+' unavailable')
                    attempt['version']=run([exe,'--version']).strip()
                    for f in ['pdf']*('pdf' in formats)+['png']*need_png:
                        target=temp/('figure.'+f)
                        if engine=='rsvg-convert':
                            cmd=[exe,'-f',f,'-o',str(target)]
                            if f=='png':cmd+=['-w',str(width),'-h',str(height)]
                            run(cmd+[str(source)])
                        else:run([exe,str(source),'--export-type='+f,'--export-filename='+str(target)]+(['--export-dpi='+str(dpi)] if f=='png' else []))
                else:raise RuntimeError('unknown renderer '+engine)
                if 'eps' in formats:
                    ink=shutil.which('inkscape')
                    if not ink:raise RuntimeError('EPS requires actual Inkscape')
                    run([ink,str(source),'--export-type=eps','--export-filename='+str(targets['eps'])])
                if 'tiff' in formats:
                    from PIL import Image
                    with Image.open(png) as im:im.save(targets['tiff'],format='TIFF',dpi=(dpi,dpi))
                for f,target in targets.items():
                    if not target.is_file() or not target.stat().st_size:raise RuntimeError(f+' output missing/empty')
                    if f=='png':
                        actual=png_size(target)
                        if any(abs(x-y)>1 for x,y in zip(actual,[width,height])):raise RuntimeError('PNG dimensions differ from requested physical size/dpi')
                    if f=='pdf' and target.read_bytes()[:5]!=b'%PDF-':raise RuntimeError('invalid PDF')
                    if f=='eps' and target.read_bytes()[:4]!=b'%!PS':raise RuntimeError('invalid EPS')
                # Commit only after all requested formats from this attempt validate.
                for f,target in targets.items():
                    dest=out.with_suffix('.'+f);shutil.copyfile(target,dest)
                    report['outputs'][f]={'path':str(dest),'bytes':dest.stat().st_size,'sha256':sha256(dest)}
                    if f=='png':report['outputs'][f]['pixels']=png_size(dest)
                report['backend']=engine;attempt['success']=True;report['status']='success';break
        except (OSError,ValueError,RuntimeError,ImportError,subprocess.SubprocessError) as e:attempt['error']=str(e)
    if report['status']!='success' and not report['errors']:report['errors']=['All actual export backends failed; inspect attempts']
    report['visual_review']='not performed'
    out.with_suffix('.export.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--formats',nargs='+',choices=['png','pdf','eps','tiff'],default=['png','pdf']);p.add_argument('--dpi',type=int,default=300);p.add_argument('--backend',default='auto',choices=['auto','cairosvg','rsvg-convert','inkscape','libreoffice'])
    a=p.parse_args();report=export_all(a.input,a.out,a.formats,a.dpi,a.backend);print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if not report['errors'] else 2
if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,ET.ParseError) as e:print('export_svg: '+str(e),file=sys.stderr);raise SystemExit(2)
