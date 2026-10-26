"""验证上传边界、任务隔离及真实 PDF 绘制；不消耗天地图请求。"""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


web = load_module('pdf_web', HERE / 'pdf_web.py')
POLYGON = {'type': 'FeatureCollection', 'features': [{'type': 'Feature',
           'properties': {'name': '测试学校'}, 'geometry': {'type': 'Polygon',
           'coordinates': [[[112.9, 27.8], [112.91, 27.8], [112.91, 27.81], [112.9, 27.8]]]}}]}


class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        web.app.config.update(TESTING=True, JOB_ROOT=Path(self.temp.name))
        web.jobs.clear()
        self.client = web.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def submit(self, content=None, filename='学校.geojson', **overrides):
        fields = dict(keys='test-key-123', dpi='150', buffer='200')
        fields.update(overrides)
        fields['file'] = (io.BytesIO(content if content is not None else json.dumps(POLYGON).encode()), filename)
        return self.client.post('/api/jobs', data=fields)

    def test_home_and_unknown_task(self):
        with self.client.get('/') as result:
            self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get('/api/jobs/unknown').status_code, 404)
        self.assertEqual(self.client.get('/api/jobs/unknown/download').status_code, 404)

    def test_rejects_invalid_json(self):
        self.assertEqual(self.submit(b'bad json').status_code, 400)

    def test_rejects_extension(self):
        self.assertEqual(self.submit(filename='input.shp').status_code, 400)

    def test_rejects_points_and_empty_collection(self):
        for data in ({'type': 'FeatureCollection', 'features': []},
                     {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [112, 27]}},
                     {'type': 'Feature', 'geometry': None}):
            self.assertEqual(self.submit(json.dumps(data).encode()).status_code, 400)

    def test_rejects_invalid_options(self):
        for fields in ({'keys': ''}, {'buffer': '0'}, {'dpi': '999'}, {'base_map': 'bad'}, {'buffer': 'oops'}):
            self.assertEqual(self.submit(**fields).status_code, 400)

    def test_cross_origin_is_blocked(self):
        result = self.client.post('/api/jobs', headers={'Origin': 'https://example.com'})
        self.assertEqual(result.status_code, 403)

    def test_upload_limit(self):
        with patch.dict(web.app.config, MAX_CONTENT_LENGTH=100):
            result = self.submit()
        self.assertEqual(result.status_code, 413)

    @patch.object(web.threading, 'Thread')
    def test_starts_one_job_with_safe_filename_and_private_status(self, thread):
        result = self.submit(filename='../../学校.geojson')
        self.assertEqual(result.status_code, 202)
        job_id = result.json['job_id']
        thread.return_value.start.assert_called_once()
        self.assertTrue((Path(self.temp.name) / job_id / 'input.geojson').is_file())
        status = self.client.get('/api/jobs/' + job_id)
        self.assertEqual(status.json['filename'], '学校.pdf')
        self.assertNotIn('test-key-123', status.get_data(as_text=True))
        self.assertEqual(self.submit().status_code, 409)
        self.assertEqual(self.client.get(f'/api/jobs/{job_id}/download').status_code, 404)
        pdf_path = Path(self.temp.name) / job_id / 'result.pdf'
        pdf_path.write_bytes(b'%PDF-test')
        web.jobs[job_id]['status'] = 'completed'
        download = self.client.get(f'/api/jobs/{job_id}/download')
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.mimetype, 'application/pdf')
        download.close()

    @patch.object(web.subprocess, 'Popen', side_effect=OSError('test worker failure'))
    def test_worker_failure_cleans_secret_config(self, popen):
        folder = Path(self.temp.name)
        web.jobs['test'] = {'status': 'running'}
        web.run_job('test', folder, {'tianditu_keys': ['test-key-123']})
        self.assertEqual(web.jobs['test']['status'], 'failed')
        self.assertFalse((folder / 'config.json').exists())


class RendererTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.renderer = load_module('pdf_renderer', HERE / '单学区文件转PDF.py')

    def test_failed_basemap_is_not_silently_exported(self):
        r = self.renderer
        with patch.object(r, 'fetch_tile', return_value=None):
            with self.assertRaisesRegex(RuntimeError, '底图下载失败'):
                r.build_basemap(112.9, 27.8, 112.91, 27.81, 14, '/tmp/unused')

    def test_pdf_is_one_a4_landscape_page_and_accepts_projected_crs(self):
        from PIL import Image
        from pypdf import PdfReader
        import geopandas as gpd
        r = self.renderer
        with tempfile.TemporaryDirectory() as temp:
            source, target = Path(temp) / 'input.geojson', Path(temp) / 'output.pdf'
            gdf = gpd.GeoDataFrame.from_features(POLYGON, crs='EPSG:4326').to_crs(epsg=3857)
            gdf.to_file(source, driver='GeoJSON')
            def mock_map(minx, miny, maxx, maxy, *args):
                self.assertLess(maxx, 180)  # 输入为投影坐标，也应转为经纬度叠加
                return Image.new('RGB', (200, 200), 'white'), (minx, miny, maxx, maxy)
            with patch.dict(r.CONFIG, dpi=150, tile_cache_dir=temp), patch.object(r, 'build_basemap', side_effect=mock_map):
                r.generate_pdf(source, target)
            pdf = PdfReader(target)
            self.assertEqual(len(pdf.pages), 1)
            box = pdf.pages[0].mediabox
            self.assertAlmostEqual(float(box.width), 841.68, places=1)
            self.assertAlmostEqual(float(box.height), 595.44, places=1)
            self.assertIn('测试学校', pdf.pages[0].extract_text())


if __name__ == '__main__':
    unittest.main()
