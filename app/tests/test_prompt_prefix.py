"""Message-prefix stability, multimodal placement and frozen request compatibility."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pptflow.providers.prompts import build_payload,request_parts,cache_usage
from pptflow.providers.text import ProviderConfig,generate


class PromptPrefix(unittest.TestCase):
    def config(self,protocol='chat-completions'):
        return ProviderConfig(model='fixture',protocol=protocol,endpoint='https://fixture.test/v1/responses' if protocol=='responses' else 'https://fixture.test/v1/chat/completions',apiKeyEnv='',maxAttempts=1)

    def test_changing_page_leaves_shared_messages_byte_identical(self):
        for protocol in ('chat-completions','responses'):
            config=self.config(protocol);context=dict(goal='制作',methods={'executor':'固定参考'*1000},outline={'title':'方案'},currentPage={'id':'one'})
            first=build_payload(config,'Return JSON',context,{'type':'object'},100,layout='segmented')
            second=build_payload(config,'Return JSON',{**context,'currentPage':{'id':'two'}},{'type':'object'},100,layout='segmented')
            key='messages' if protocol=='chat-completions' else 'input'
            self.assertEqual(first[key][:-1],second[key][:-1]);self.assertNotEqual(first[key][-1],second[key][-1])
            self.assertEqual(request_parts(first,protocol)[1:],(context,{'type':'object'}))

    def test_image_belongs_to_dynamic_message_and_reference_keeps_user_role(self):
        for protocol in ('chat-completions','responses'):
            payload=build_payload(self.config(protocol),'Return JSON',dict(methods={'executor':'参考'},materials='原文'),{},100,layout='segmented',images=['data:image/png;base64,a'])
            messages=payload.get('messages',payload.get('input'))
            self.assertEqual(messages[-1]['content'][-1]['type'],'image_url' if protocol=='chat-completions' else 'input_image')
            self.assertTrue(all(m['role']=='user' for m in messages[1:]))
            self.assertEqual(request_parts(payload,protocol)[1]['materials'],'原文')

    def test_cached_legacy_payload_is_not_rewritten_and_changed_input_still_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);config=self.config()
            response=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))],usage={'prompt_tokens':1000}))
            with patch('pptflow.providers.text.send_model',return_value=(response,200,'fixture')) as send:
                generate(config,'Return JSON',{'methods':{'old':'保持'}}, {},root,resume=True)
                frozen=(root/'request.json').read_bytes()
                self.assertEqual(generate(config,'Return JSON',{'methods':{'old':'保持'}}, {},root,resume=True,prompt_layout='segmented'),{'ok':True})
                self.assertEqual(send.call_count,1);self.assertEqual((root/'request.json').read_bytes(),frozen)
                with self.assertRaisesRegex(ValueError,'Saved model request changed'):
                    generate(config,'Return JSON',{'methods':{'old':'改变'}}, {},root,resume=True,prompt_layout='segmented')

    def test_segmented_completed_result_reuses_same_payload(self):
        with tempfile.TemporaryDirectory() as temporary:
            config=self.config();response=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))]))
            with patch('pptflow.providers.text.send_model',return_value=(response,200,'fixture')) as send:
                for _ in range(2):generate(config,'Return JSON',{'methods':{'core':'固定'},'currentPage':'one'}, {},Path(temporary),resume=True,prompt_layout='segmented')
                self.assertEqual(send.call_count,1)

    def test_missing_cache_fields_differ_from_reported_zero(self):
        self.assertIsNone(cache_usage({'prompt_tokens':1000})['cachedInputTokens'])
        zero=cache_usage({'prompt_tokens':1000,'prompt_tokens_details':{'cached_tokens':0}})
        self.assertTrue(zero['cacheFieldPresent']);self.assertEqual(zero['reportedHitRate'],0)
        self.assertEqual(cache_usage({'input_tokens':1000,'input_tokens_details':{'cached_tokens':800}})['reportedHitRate'],0.8)


if __name__=='__main__':unittest.main()
