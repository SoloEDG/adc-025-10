import unittest,xml.etree.ElementTree as ET
from xmlstream import Engine
X='<r xmlns="urn:a"><item id="1">甲&amp;乙<![CDATA[<x>]]></item><s xmlns="urn:b"><item id="2"/></s><item id="3"/></r>'.encode()
def run(chunks,queries=None):
 e=Engine(queries or {'q':'//a:item'},{'a':'urn:a'})
 out=[]
 for b in chunks:out+=e.feed(b)
 out+=e.finish();return out,e
class Stream(unittest.TestCase):
 def test_all_single_cuts(self):
  expected,_=run([X])
  for i in range(len(X)+1):self.assertEqual(run([X[:i],b'',X[i:]])[0],expected)
 def test_utf16(self):self.assertEqual(run([X])[0],run([X.decode().encode('utf-16')])[0])
 def test_namespace(self):
  results,e=run([X]);self.assertEqual([ET.fromstring(r.xml).attrib['id'] for r in results],['1','3']);self.assertTrue(e.document_valid)
 def test_static_prefix(self):
  r,_=run([b'<z xmlns:a="urn:b"><a:item/><b:item xmlns:b="urn:a"/></z>']);self.assertEqual(len(r),1)
 def test_default_not_attribute(self):
  r,_=run([b'<r xmlns="urn:a"><item id="x"/><item a:id="x" xmlns:a="urn:a"/></r>'],{'q':"//a:item[@id='x']"});self.assertEqual(len(r),1)
 def test_nested_order(self):
  r,_=run([b'<r><x><x/></x><x/></r>'],{'a':'//x','b':'/r/x'});self.assertEqual([(x.node_id,x.query) for x in r],[(2,'a'),(2,'b'),(3,'a'),(4,'a'),(4,'b')])
 def test_independent_fragment(self):
  r,_=run([b'<r xmlns:p="u" xmlns:q="v"><p:x q:a="z"><q:y/></p:x></r>'],{'q':'//p:x'}) if False else (None,None)
  e=Engine({'q':'//p:x'},{'p':'u'});r=e.feed(b'<r xmlns:p="u" xmlns:q="v"><p:x q:a="z"><q:y/></p:x></r>')+e.finish();n=ET.fromstring(r[0].xml);self.assertEqual(n.tag,'{u}x');self.assertEqual(n[0].tag,'{v}y')
 def test_duplicate_expanded_attribute(self):
  with self.assertRaises(ValueError):run([b'<r xmlns:a="u" xmlns:b="u" a:x="1" b:x="2"/>'])
 def test_unbound_prefix(self):
  with self.assertRaises(ValueError):run([b'<p:r/>'])
 def test_dtd_rejected(self):
  with self.assertRaises(ValueError):run([b'<!DOCTYPE r [<!ENTITY x "hello">]><r>&x;</r>'])
 def test_error_terminal(self):
  e=Engine({'q':'//x'});first=e.feed(b'<r><x/>');self.assertEqual(first[0].confirmation,'subtree_closed')
  with self.assertRaises(ValueError):e.feed(b'</bad>')
  self.assertFalse(e.document_valid)
  with self.assertRaises(ValueError):e.feed(b'</r>')
 def test_truncation(self):
  e=Engine({'q':'//x'});e.feed(b'<r><x>')
  with self.assertRaises(ValueError):e.finish()
 def test_unsupported_is_explicit(self):
  for q in ['//x[last()]','//x[y="ok"]','//x|//y']:
   with self.assertRaises(ValueError):Engine({'q':q})
 def test_text_callback_invariance(self):
  r,_=run([bytes([b]) for b in X]);self.assertEqual(ET.fromstring(r[0].xml).text,'甲&乙<x>')
if __name__=='__main__':unittest.main()
