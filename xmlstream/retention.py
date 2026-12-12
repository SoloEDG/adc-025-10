from xml.sax.saxutils import escape,quoteattr
class Retention:
    """Own serialized selected subtrees; intentionally no cross-root sharing."""
    def __init__(self):self.active={};self.bytes_live=0;self.peak_bytes=0
    def _append(self,key,text):
        self.active[key].append(text);self.bytes_live+=len(text.encode());self.peak_bytes=max(self.peak_bytes,self.bytes_live)
    def start(self,frame,attrs,scope,selected):
        for key in tuple(self.active):self._append(key,'<'+frame.raw_name+''.join(' '+k+'='+quoteattr(v) for k,v in attrs.items())+'>')
        if selected:
            copied=dict(attrs)
            for prefix,uri in scope.items():
                if prefix=='xml':continue
                copied['xmlns'+(':'+prefix if prefix else '')]=uri
            self.active[frame.node_id]=[]
            self._append(frame.node_id,'<'+frame.raw_name+''.join(' '+k+'='+quoteattr(v) for k,v in copied.items())+'>')
    def text(self,value):
        # Coalesce callbacks without changing the Unicode string value.
        for key in tuple(self.active):self._append(key,escape(value))
    def end(self,frame):
        for key in tuple(self.active):self._append(key,'</'+frame.raw_name+'>')
        if frame.node_id not in self.active:return None
        parts=self.active.pop(frame.node_id);result=''.join(parts);self.bytes_live-=sum(len(p.encode()) for p in parts);return result
    def abort(self):
        """Drop undelivered payloads after a terminal parse failure."""
        self.active.clear();self.bytes_live=0
