from xml.parsers import expat
class Lexer:
    """Incremental XML 1.0 byte lexer. Never resolve DTD/external resources."""
    def __init__(self,start,end,text):
        self.parser=expat.ParserCreate();p=self.parser
        p.StartElementHandler=start;p.EndElementHandler=end;p.CharacterDataHandler=text
        p.StartDoctypeDeclHandler=self._deny;p.ExternalEntityRefHandler=self._deny
        self.failed=False;self.done=False;self.bytes_received=0
    def _deny(self,*args):raise ValueError('DTD/external entities are unsupported')
    def feed(self,chunk,final=False):
        if self.failed or self.done:raise ValueError('terminal parser')
        if not isinstance(chunk,bytes):raise TypeError('feed requires bytes')
        if not chunk and not final:return
        self.bytes_received+=len(chunk)
        try:self.parser.Parse(chunk,final)
        except Exception as error:
            self.failed=True
            raise ValueError('XML error at byte %d: %s'%(self.parser.ErrorByteIndex,error)) from error
        self.done=final
