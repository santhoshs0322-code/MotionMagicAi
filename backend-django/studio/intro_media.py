"""Byte-range streaming for the small public introduction clip."""
import re

from django.http import FileResponse, HttpResponse, HttpResponseNotModified, StreamingHttpResponse


def response(request,path,etag):
    size=path.stat().st_size
    if request.headers.get("If-None-Match")==etag:
        result=HttpResponseNotModified()
    else:
        value=request.headers.get("Range","")
        if request.headers.get("If-Range",etag)!=etag:
            value=""
        if value:
            match=re.fullmatch(r"bytes=(\d*)-(\d*)",value)
            try:
                if not match or not any(match.groups()):
                    raise ValueError()
                start,end=match.groups()
                if start:
                    start=int(start);end=min(int(end),size-1) if end else size-1
                else:
                    suffix=int(end)
                    if suffix<=0:raise ValueError()
                    start=max(0,size-suffix);end=size-1
                if not 0<=start<=end<size:raise ValueError()
            except ValueError:
                result=HttpResponse(status=416)
                result["Content-Range"]=f"bytes */{size}"
            else:
                def chunks():
                    with path.open("rb") as source:
                        source.seek(start);remaining=end-start+1
                        while remaining:
                            chunk=source.read(min(64*1024,remaining))
                            if not chunk:return
                            remaining-=len(chunk);yield chunk
                result=StreamingHttpResponse(chunks(),status=206,content_type="video/mp4")
                result["Content-Length"]=end-start+1
                result["Content-Range"]=f"bytes {start}-{end}/{size}"
        else:
            result=FileResponse(path.open("rb"),content_type="video/mp4")
    result["Accept-Ranges"]="bytes"
    result["ETag"]=etag
    result["Cache-Control"]="public, max-age=31536000, immutable"
    return result
