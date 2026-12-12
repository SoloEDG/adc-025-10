XML='http://www.w3.org/XML/1998/namespace'
XMLNS='http://www.w3.org/2000/xmlns/'
class Namespaces:
    def __init__(self):self._stack=[{'xml':XML}]
    @property
    def current(self):return self._stack[-1]
    def enter(self,attrs):
        bindings=dict(self.current);decl={}
        for key,value in attrs.items():
            if key=='xmlns' or key.startswith('xmlns:'):
                prefix='' if key=='xmlns' else key[6:]
                if ':' in prefix or prefix=='xmlns' or value==XMLNS or (prefix=='xml')!=(value==XML):raise ValueError('reserved namespace binding')
                if prefix and not value:raise ValueError('prefix cannot be undeclared in Namespaces1.0')
                bindings[prefix]=value;decl[prefix]=value
        self._stack.append(bindings);return decl
    def exit(self):
        if len(self._stack)==1:raise ValueError('namespace stack underflow')
        self._stack.pop()
    def reset(self):
        self._stack=[{'xml':XML}]
    def expand(self,name,attribute=False):
        bits=name.split(':')
        if len(bits)>2 or any(not x for x in bits):raise ValueError('invalid qualified name')
        if len(bits)==2:
            prefix,local=bits
            if prefix not in self.current or not self.current[prefix]:raise ValueError('unbound namespace prefix')
            return self.current[prefix],local
        return ('' if attribute else self.current.get('','')),name
