import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sync_vendor_skills as vendor
from workspace_doctor import check_link
from media_review import assess, sample_times, cue_samples


class VendorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.root_patch = patch.object(vendor, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def test_digest_ignores_text_checkout_eol_but_preserves_binary(self):
        directory = self.root / 'source-eol'
        directory.mkdir()
        text = directory / 'SKILL.md'
        binary = directory / 'asset'
        text.write_bytes(b'a\nb\n')
        binary.write_bytes(b'\0\r\n')
        original = vendor.tree_digest(directory)
        text.write_bytes(b'a\r\nb\r\n')
        self.assertEqual(vendor.tree_digest(directory), original)
        binary.write_bytes(b'\0\n')
        self.assertNotEqual(vendor.tree_digest(directory), original)

    def test_destinations_cannot_replace_repository_or_escape_vendor(self):
        for destination in ('.', 'vendor', 'tools', '../escape'):
            with self.assertRaises(ValueError):
                vendor.repo_path(destination)
        self.assertEqual(vendor.repo_path('vendor/owner/skill'), self.root / 'vendor/owner/skill')

    def test_copy_excludes_git_preserves_license_and_rejects_links(self):
        checkout = self.root / 'checkout'
        checkout.mkdir()
        (checkout / 'SKILL.md').write_text('---\nname: test\n---\n')
        (checkout / '.git').mkdir()
        (checkout / '.git/config').write_text('not for distribution')
        staged = self.root / 'staged'
        vendor.copy_source(checkout, checkout, staged, {})
        self.assertFalse((staged / '.git').exists())
        (checkout / 'secret-link').symlink_to('/etc/passwd')
        with self.assertRaises(ValueError):
            vendor.copy_source(checkout, checkout, self.root / 'unsafe', {})
        self.assertFalse((self.root / 'unsafe').exists())

    def test_integrity_detects_edit_and_ignores_generated_bytecode(self):
        target = self.root / 'vendor/test'
        target.mkdir(parents=True)
        (target / 'SKILL.md').write_text('content')
        config = {'destination': 'vendor/test', 'commit': 'a' * 40, 'license': 'MIT', 'sha256': vendor.tree_digest(target)}
        (target / '__pycache__').mkdir()
        (target / '__pycache__/x.pyc').write_bytes(b'generated')
        vendor.verify('test', config)
        (target / 'SKILL.md').write_text('local edit')
        with self.assertRaises(ValueError):
            vendor.verify('test', config)

    def test_locked_restore_and_tracking_update_use_real_git(self):
        upstream = self.root / 'upstream'
        upstream.mkdir()
        def git(*args):
            return vendor.run('git', '-C', str(upstream), *args)
        git('init', '-q', '-b', 'main')
        git('config', 'user.email', 'test@example.invalid')
        git('config', 'user.name', 'Fixture')
        (upstream / 'SKILL.md').write_text('first')
        (upstream / 'LICENSE').write_text('test license')
        git('add', '.')
        git('commit', '-qm', 'first')
        first = git('rev-parse', 'HEAD')
        (upstream / 'SKILL.md').write_text('second')
        git('add', '.')
        git('commit', '-qm', 'second')
        manifest = self.root / 'vendor/skills.json'
        manifest.parent.mkdir()
        config = {'repository': str(upstream), 'destination': 'vendor/test', 'ref': 'main', 'commit': first,
                  'subdirectory': '.', 'license': 'MIT'}
        manifest.write_text(json.dumps({'version': 1, 'skills': {'test': config}}))
        with patch.object(vendor, 'MANIFEST', manifest):
            vendor.sync(['test'], None, locked=True)
            self.assertEqual((self.root / 'vendor/test/SKILL.md').read_text(), 'first')
            self.assertFalse((self.root / 'vendor/test/.git').exists())
            before_manifest = manifest.read_bytes()
            original_replace = Path.replace
            def fail_manifest_replace(source, destination):
                if Path(destination) == manifest:
                    raise OSError('simulated manifest write failure')
                return original_replace(source, destination)
            with patch.object(Path, 'replace', fail_manifest_replace):
                with self.assertRaises(OSError):
                    vendor.sync(['test'], None)
            self.assertEqual((self.root / 'vendor/test/SKILL.md').read_text(), 'first')
            self.assertEqual(manifest.read_bytes(), before_manifest)
            self.assertEqual(list(manifest.parent.glob('.*.backup-*')), [])
            vendor.sync(['test'], None)
            self.assertEqual((self.root / 'vendor/test/SKILL.md').read_text(), 'second')
            saved = json.loads(manifest.read_text())
            saved['skills']['test']['localPatches'] = [{'reason': 'keep local adaptation'}]
            manifest.write_text(json.dumps(saved))
            with self.assertRaises(RuntimeError):
                vendor.sync(['test'], None)
            self.assertEqual((self.root / 'vendor/test/SKILL.md').read_text(), 'second')

    def test_extra_license_is_copied_from_repository_root(self):
        checkout = self.root / 'checkout'
        source = checkout / 'skill'
        source.mkdir(parents=True)
        (source / 'SKILL.md').write_text('content')
        (checkout / 'LICENSE').write_text('license')
        vendor.copy_source(checkout, source, self.root / 'copied', {'extraFiles': {'LICENSE': 'UPSTREAM-LICENSE'}})
        self.assertEqual((self.root / 'copied/UPSTREAM-LICENSE').read_text(), 'license')

    def test_selected_reference_preserves_bytes_and_excludes_media(self):
        checkout = self.root / 'checkout'
        (checkout / 'prompts').mkdir(parents=True)
        (checkout / 'README.md').write_bytes(b'upstream entry\r\n')
        (checkout / 'LICENSE').write_text('license')
        (checkout / 'prompts/line.md').write_text('a useful reference')
        (checkout / 'video.mp4').write_bytes(b'large unselected artifact')
        config = {'includePaths': ['README.md', 'LICENSE', 'prompts'], 'entrypoint': 'README.md'}
        staged = self.root / 'selected'
        vendor.copy_source(checkout, checkout, staged, config)
        self.assertEqual((staged / 'README.md').read_bytes(), b'upstream entry\r\n')
        self.assertEqual((staged / 'prompts/line.md').read_text(), 'a useful reference')
        self.assertFalse((staged / 'video.mp4').exists())
        for paths in (['../outside'], ['/tmp'], ['prompts', 'prompts/line.md'], ['.git'], []):
            with self.assertRaises(ValueError):
                vendor.copy_source(checkout, checkout, self.root / 'invalid', {**config, 'includePaths': paths})
        (checkout / 'linked').symlink_to(checkout / 'prompts', target_is_directory=True)
        with self.assertRaises(ValueError):
            vendor.copy_source(checkout, checkout, self.root / 'linked-copy',
                               {'includePaths': ['README.md', 'linked/line.md'], 'entrypoint': 'README.md'})
        self.assertFalse((self.root / 'linked-copy').exists())

    def test_reference_selection_survives_locked_sync_and_missing_file(self):
        upstream = self.root / 'upstream'
        upstream.mkdir()
        def git(*args):
            return vendor.run('git', '-C', str(upstream), *args)
        git('init', '-q', '-b', 'main')
        git('config', 'user.email', 'test@example.invalid')
        git('config', 'user.name', 'Fixture')
        (upstream / 'README.md').write_text('reference')
        (upstream / 'LICENSE').write_text('license')
        (upstream / 'unselected.mp4').write_bytes(b'not copied')
        git('add', '.')
        git('commit', '-qm', 'reference')
        commit = git('rev-parse', 'HEAD')
        manifest = self.root / 'vendor/skills.json'
        manifest.parent.mkdir()
        config = {'repository': str(upstream), 'ref': 'main', 'commit': commit, 'subdirectory': '.',
                  'destination': 'vendor/reference', 'license': 'MIT', 'discovery': False,
                  'entrypoint': 'README.md', 'includePaths': ['README.md', 'LICENSE']}
        manifest.write_text(json.dumps({'version': 1, 'skills': {'reference': config}}))
        with patch.object(vendor, 'MANIFEST', manifest):
            vendor.sync(['reference'], None, locked=True)
            self.assertFalse((self.root / 'vendor/reference/unselected.mp4').exists())
            saved = vendor.load_manifest()
            vendor.verify('reference', saved['skills']['reference'])
            (upstream / 'README.md').unlink()
            git('add', '.')
            git('commit', '-qm', 'remove required file')
            before = manifest.read_bytes()
            with self.assertRaises(FileNotFoundError):
                vendor.sync(['reference'], None)
            self.assertEqual(manifest.read_bytes(), before)
            self.assertEqual((self.root / 'vendor/reference/README.md').read_text(), 'reference')


class DiscoveryTests(unittest.TestCase):
    def test_repairs_newline_target_without_replacing_real_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'target'
            target.mkdir()
            link = root / 'skill'
            link.symlink_to('target\n')
            self.assertIsNotNone(check_link(link, target, False))
            self.assertIsNone(check_link(link, target, True))
            self.assertEqual(link.resolve(), target.resolve())
            existing = root / 'existing'
            existing.mkdir()
            self.assertIsNotNone(check_link(existing, target, True))
            self.assertTrue(existing.is_dir())


class MediaTests(unittest.TestCase):
    def test_actual_stream_properties_are_checked(self):
        metadata = {'streams': [{'codec_type': 'video', 'width': 1920, 'height': 1080,
                    'pix_fmt': 'yuv420p', 'codec_name': 'h264', 'duration': '6'}], 'format': {'duration': '6.02'}}
        self.assertTrue(assess(metadata, 6, (1920, 1080))['ok'])
        report = assess(metadata, 30, (1080, 1920), True)
        self.assertFalse(report['ok'])
        self.assertEqual(len(report['errors']), 3)
        self.assertEqual(report['visualReview'], 'pending')
        self.assertFalse(assess({'streams': []})['ok'])

    def test_sampling_includes_opening_and_excludes_missing_endpoint(self):
        times = sample_times(6, 12)
        self.assertEqual(times[0], 0)
        self.assertLess(times[-1], 6)
        self.assertEqual(len(set(times)), 12)

    def test_cue_sampling_covers_hits_and_rejects_invalid_timing(self):
        cues = {'schemaVersion': 1, 'fps': 30, 'events': [
            {'id': 'open', 't': 0}, {'id': 'hit', 't': 1}, {'id': 'end', 't': 1.99}]}
        result = cue_samples(cues, 2, 30)
        self.assertEqual(result[0]['samples'][0], 0)
        self.assertEqual(result[1]['samples'], [0.966667, 1, 1.033333])
        self.assertLess(max(result[2]['samples']), 2)
        for events in ([{'id':'x', 't':float('nan')}], [{'id':'x', 't':-1}], [{'id':'x', 't':2}],
                       [{'id':'x', 't':True}], [{'id':'x','t':1},{'id':'x','t':1.2}], []):
            with self.assertRaises(ValueError):
                cue_samples({**cues, 'events': events}, 2, 30)
        with self.assertRaises(ValueError):
            cue_samples({**cues, 'fps':24}, 2, 30)


if __name__ == '__main__':
    unittest.main()
