from unittest.mock import Mock, patch

from django.test import TestCase, override_settings

from . import storage
from .errors import Problem
from .models import Account, Asset


@override_settings(GEMINI_MAX_INPUT_BYTES=1024)
class BasicUploadSecurityTests(TestCase):
    def setUp(self):
        self.account = Account.objects.create(google_sub='basic-upload-user',email='upload@example.test')

    @patch('studio.storage.client')
    def test_input_size_is_bounded_before_any_s3_reservation(self, s3):
        for mime,size in [('image/png',1025),('video/mp4',200*1024**2+1),('audio/wav',32*1024**2+1),('image/png',True)]:
            with self.assertRaises(Problem):storage.begin_upload(self.account,mime,size)
        self.assertFalse(Asset.objects.exists())
        s3.assert_not_called()

    @patch('studio.storage.client')
    def test_normal_upload_uses_only_its_account_prefix_and_exact_byte_limit(self, s3):
        asset,_ = storage.begin_upload(self.account,'image/png',100)
        self.assertEqual(str(asset.account_id),str(self.account.pk))
        self.assertTrue(asset.key.startswith(f'accounts/{self.account.pk}/image/uploaded/'))
        self.assertIn(['content-length-range',100,100],s3.return_value.generate_presigned_post.call_args.kwargs['Conditions'])
