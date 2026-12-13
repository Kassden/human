"""Synthetic coverage failures model the actual quotation-for-guide substitution."""
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import human_document as doc


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.req, self.mapping, self.text = [self.root/n for n in ['requirements.json','coverage.json','output.txt']]
        self.req.write_text(json.dumps({'version':1,'requirements':[
            {'id':'scope','description':'Business and market scope'},
            {'id':'conversion','description':'All applicable conversion rates'},
            {'id':'costs','description':'Factory and staffing assumptions'},
            {'id':'valuation','description':'Valuation method and uncertainty'}]}))
        self.text.write_text('The business scope is specified. The conversion rate is specified. Costs are explained. Valuation remains a scenario.')

    def make(self, chosen=('scope','conversion','costs','valuation')):
        text=self.text.read_text()
        phrases=dict(zip(['scope','conversion','costs','valuation'],[
            'The business scope is specified.','The conversion rate is specified.',
            'Costs are explained.','Valuation remains a scenario.']))
        m={'version':1,'requirements_sha256':doc.sha(self.req.read_bytes()),
           'output_sha256':doc.sha(self.text.read_bytes()),'items':[]}
        for i in chosen:
            q=phrases[i];start=text.index(q)
            m['items'].append({'id':i,'status':'covered','start':start,'end':start+len(q),'quote':q})
        self.mapping.write_text(json.dumps(m));return m

    def test_complete_mapping_is_mechanical_not_semantic_certificate(self):
        self.make();r=doc.check(self.req,self.mapping,self.text)
        self.assertTrue(r['mechanical_coverage']);self.assertEqual(r['completion'],'not_certified')
        self.assertEqual(r['semantic_review'],'required')

    def test_storage_failure_literal_quotes_cannot_delete_required_topics(self):
        self.make(('scope','conversion'))
        r=doc.check(self.req,self.mapping,self.text)
        self.assertFalse(r['mechanical_coverage']);self.assertEqual(r['missing'],['costs','valuation'])
        p=subprocess.run([sys.executable,str(Path(doc.__file__)),'check','--requirements',str(self.req),
                          '--mapping',str(self.mapping),'--text',str(self.text)],capture_output=True,text=True)
        self.assertEqual(p.returncode,2);self.assertFalse(json.loads(p.stdout)['mechanical_coverage'])

    def test_sidecar_gap_is_not_a_completion_pass(self):
        m=self.make(('scope','conversion','costs'))
        m['items'].append({'id':'valuation','status':'gap','reason':'No eligible explanatory wording found'})
        self.mapping.write_text(json.dumps(m));r=doc.check(self.req,self.mapping,self.text)
        self.assertFalse(r['mechanical_coverage']);self.assertIn('valuation',r['gaps'])

    def test_checklist_cannot_be_shrunk_after_wording_selection(self):
        self.make();r=json.loads(self.req.read_text());r['requirements'].pop()
        self.req.write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,'Requirements or final text changed'):
            doc.check(self.req,self.mapping,self.text)

    def test_changed_text_fabricated_quote_and_duplicate_mapping(self):
        m=self.make();self.text.write_text(self.text.read_text()+' Extra text.')
        with self.assertRaises(ValueError):doc.check(self.req,self.mapping,self.text)
        m['output_sha256']=doc.sha(self.text.read_bytes());m['items'][0]['quote']='An invented explanation.'
        self.mapping.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,'exact nonempty'):doc.check(self.req,self.mapping,self.text)
        m=self.make();m['items'].append(m['items'][0]);self.mapping.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,'duplicate'):doc.check(self.req,self.mapping,self.text)

    def test_native_docx_readback_rejects_substitute_text(self):
        native=self.root/'final.docx'
        with zipfile.ZipFile(native,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Actual final document.</w:t></w:r></w:p></w:body></w:document>')
        m=self.make();m['artifact']={'path':str(native),'sha256':doc.sha(native.read_bytes())}
        self.mapping.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,'native final-artifact extraction'):
            doc.check(self.req,self.mapping,self.text,native)
        self.assertEqual(doc.extract(native),b'Actual final document.\n')

    def test_native_text_bound_and_extract_refuses_overwrite(self):
        m=self.make();m['artifact']={'path':str(self.text),'sha256':doc.sha(self.text.read_bytes())}
        self.mapping.write_text(json.dumps(m));self.assertTrue(doc.check(self.req,self.mapping,self.text,self.text)['artifact_readback'])
        out=self.root/'readback.txt'
        command=[sys.executable,str(Path(doc.__file__)),'extract','--artifact',str(self.text),'--output',str(out)]
        self.assertEqual(subprocess.run(command,capture_output=True).returncode,0)
        self.assertEqual(out.read_bytes(),self.text.read_bytes())
        self.assertEqual(subprocess.run(command,capture_output=True).returncode,2)

    def test_docx_hidden_or_revised_text_cannot_qualify_as_coverage(self):
        prefix='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        suffix='</w:body></w:document>'
        visible='<w:p><w:r><w:t>Visible summary only.</w:t></w:r></w:p>'
        cases=[
            ('<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Capacity is 42 MWh.</w:t></w:r></w:p>',None),
            ('<w:del><w:p><w:r><w:t>Capacity is 42 MWh.</w:t></w:r></w:p></w:del>',None),
            ('<w:p><w:r><w:t>Capacity is 42 MWh.</w:t></w:r></w:p>',
             '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:style><w:rPr><w:vanish/></w:rPr></w:style></w:styles>')]
        for i,(body,styles) in enumerate(cases):
            with self.subTest(case=i):
                native=self.root/f'hidden{i}.docx'
                with zipfile.ZipFile(native,'w') as z:
                    z.writestr('word/document.xml',prefix+visible+body+suffix)
                    if styles:z.writestr('word/styles.xml',styles)
                with self.assertRaisesRegex(ValueError,'rendered PDF readback'):
                    doc.extract(native)

    @unittest.skipUnless(shutil.which('pdftotext'), 'Optional PDF readback requires Poppler')
    def test_actual_pdf_artifact_extraction_and_coverage(self):
        # Minimal synthetic PDF, not a source-human-authorship fixture.
        stream=b'BT /F1 12 Tf 72 720 Td (Capacity is 42 MWh.) Tj ET'
        objects=[b'<< /Type /Catalog /Pages 2 0 R >>',
                 b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
                 b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
                 b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
                 b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
        raw=b'%PDF-1.4\n';offsets=[0]
        for i,obj in enumerate(objects,1):
            offsets.append(len(raw));raw+=str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n'
        xref=len(raw);raw+=b'xref\n0 6\n0000000000 65535 f \n'
        raw+=b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets[1:])
        raw+=b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+str(xref).encode()+b'\n%%EOF\n'
        native=self.root/'final.pdf';native.write_bytes(raw)
        extracted=doc.extract(native);self.assertIn(b'Capacity is 42 MWh.',extracted)
        self.text.write_bytes(extracted)
        self.req.write_text(json.dumps({'version':1,'requirements':[{'id':'capacity','description':'Capacity assumption'}]}))
        quote='Capacity is 42 MWh.';start=self.text.read_text().index(quote)
        self.mapping.write_text(json.dumps({'version':1,'requirements_sha256':doc.sha(self.req.read_bytes()),
            'output_sha256':doc.sha(extracted),'artifact':{'path':str(native),'sha256':doc.sha(raw)},
            'items':[{'id':'capacity','status':'covered','start':start,'end':start+len(quote),'quote':quote}]}))
        report=doc.check(self.req,self.mapping,self.text,native)
        self.assertTrue(report['artifact_readback']);self.assertTrue(report['mechanical_coverage'])
        self.assertEqual(report['rendered_visibility'],'not_evaluated')


if __name__=='__main__':unittest.main()
