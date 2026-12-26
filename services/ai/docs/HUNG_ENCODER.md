# Bộ mã hóa MiniLM của Hưng

## Phạm vi hiện có

Encoder dùng trọng số MiniLM cố định trên CPU qua PyTorch. Hàm
`app.ml.encoder.encode(texts)` nhận danh sách chuỗi, giữ thứ tự và trả NumPy
`float32` có kích thước N × 384, chuẩn hóa L2. Danh sách rỗng trả ma trận 0 × 384.
Chuỗi trắng hoặc dữ liệu sai kiểu bị từ chối.

Mô hình được nạp từ ổ đĩa khi gọi lần đầu và dùng chung trong cùng tiến trình.
Các câu được chuẩn hóa bằng `app.nlu.features.normalize`. ONNX đã cài thư viện,
chưa có backend ONNX trong encoder. Chưa đo RAM hay p95 toàn dịch vụ và chưa
ghép kiểm tra sẵn sàng với FastAPI.

## Mốc kiểm chứng ban đầu trên Docker Linux

Hai báo cáo `pytorch-docker-1.json` và `onnx-docker-1.json` trong
`artifacts/benchmarks/encoder/` có cùng mã kiểm tra cấu hình và câu mẫu. Cả hai
dùng Python 3.13.18, một luồng suy luận, 20 lượt làm nóng và 200 lượt đo batch
size 1. Mỗi backend chạy trong container riêng với giới hạn 2 CPU và 3 GiB RAM.

| Backend | p50 (ms) | p95 (ms) | RAM đỉnh quan sát (MiB) | Lỗi |
| --- | ---: | ---: | ---: | ---: |
| PyTorch CPU | 32,197 | 51,753 | 813,6 | 0/200 |
| ONNX Runtime CPU | 16,908 | 45,576 | 1385,3 | 0/200 |

Kiểm thử trọng số thật trên Docker đạt 9 ca cho PyTorch và ONNX. So sánh 6 câu
mẫu trên Windows trước đó đạt cosine nhỏ nhất 0,999999940 và sai lệch tuyệt đối
lớn nhất khoảng 1,27 × 10⁻⁷. Đây là kiểm chứng tính đúng đắn ban đầu.

Giữ PyTorch làm backend tạm thời trong `encode()` để tiếp tục làm các phần chức
năng. Trong lượt đo này, ONNX nhanh hơn nhưng dùng RAM cao hơn. Chưa chọn backend
chính thức chỉ từ một lượt. Không thay đổi trọng số hoặc thêm lượng tử hóa.

Số đo Linux đang lấy mẫu RSS mỗi 10 ms và có thể bỏ sót đỉnh ngắn. PyTorch dưới
1 GB trong lượt đo riêng này chưa chứng minh toàn AI Service đạt mục tiêu RAM
hoặc p95. Chưa đo theo lô, câu dài hay lặp đủ ba lần. Gom các phép đo còn lại vào
đợt đánh giá sau. Mốc tiếp theo là FAQ mẫu, thẻ mẫu, kiểu `Handoff` và widget tối
thiểu theo [kế hoạch bàn giao](HUNG_AI.md#ban-giao).

## Chuẩn bị môi trường

Các lệnh dưới dùng Git Bash tại `services/ai/`. Nếu chưa có môi trường ảo,
tạo bằng `uv venv --python 3.13 .venv`.

```bash
uv pip install --python .venv/Scripts/python.exe --torch-backend cpu -r requirements-encoder.txt
uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt
./.venv/Scripts/python.exe -m training.prepare_encoder
```

[encoder-config.json](../app/ml/encoder-config.json) cố định bản nguồn
`e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. Script chuẩn bị tải tệp vào
`artifacts/releases/encoders/<revision>/pytorch/`. Thư mục `artifacts/` không vào Git.
Sau bước tải, encoder có thể nạp từ ổ đĩa bằng `local_files_only=True`.

Để chuẩn bị thêm bản ONNX tiêu chuẩn từ cùng phiên bản nguồn, chạy lệnh sau.

```bash
./.venv/Scripts/python.exe -m training.prepare_encoder --backend onnx
```

Tệp được lưu dưới `artifacts/releases/encoders/<revision>/onnx/`, giữ cấu trúc
kho nguồn. Trọng số nằm tại `onnx/model.onnx` bên trong thư mục này, cùng tokenizer,
cấu hình và manifest riêng. Lệnh mặc định vẫn chuẩn bị PyTorch. Bước tải ONNX
chưa chuyển backend của `encode()` và chưa chứng minh hai backend tương đương.

`requirements-encoder.txt` khóa các phụ thuộc chính. Các phụ thuộc gián tiếp chưa
được khóa toàn bộ. Xem phiên bản thực tế trong manifest mẫu khi đối chiếu kết quả.

## Giao diện dùng chung

```python
from app.ml.encoder import encode

vectors = encode(["Tôi muốn tìm lịch khám", "Tôi muốn đổi ngày"])
assert vectors.shape == (2, 384)
```

Huy gọi qua `app.nlu.features.minilm_features`. Quân truyền `encode` cho
`training.train_specialty.vectors`. Khi cần mã encoder cho lệnh huấn luyện hoặc
phát hành, ghi lại cấu hình, backend và phiên bản thư viện tương ứng. Chưa có bản
phát hành chính thức của nhóm. Thay encoder cần tạo lại vector phụ thuộc.

## Bộ vector tham chiếu

[encoder_samples.json](../data/encoder_samples.json) gồm 6 câu AI soạn riêng để
kiểm tra giao diện. Các câu này không dùng để kết luận chất lượng FAQ hoặc mô hình.

Để Hưng tạo bộ tham chiếu từ mô hình cục bộ, chạy lệnh sau.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./.venv/Scripts/python.exe -m training.export_encoder_samples
```

Kết quả nằm trong `artifacts/releases/encoders/<revision>/samples/`.

| Tệp | Nội dung |
| --- | --- |
| `sample_texts.json` | Câu gốc, mã mẫu và văn bản đã chuẩn hóa |
| `sample_vectors.npy` | Ma trận 6 × 384 theo đúng thứ tự mẫu |
| `manifest.json` | Cấu hình, thứ tự mã mẫu, phiên bản thư viện và SHA-256 của hai tệp |

Huy và Quân cần nhận cùng bộ ba tệp này để đối chiếu. Lệnh xuất sẽ ghi lại các tệp,
vì vậy giữ nguyên bản tham chiếu nhận từ Hưng trước khi chạy phép so sánh.

Sau khi đặt bộ tham chiếu vào đúng thư mục, chạy đoạn sau từ `services/ai/`.

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./.venv/Scripts/python.exe - <<'PY'
import hashlib
import json

import numpy as np

from app.ml.encoder import CONFIG_PATH, ROOT, encode

config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
folder = ROOT / "artifacts/releases/encoders" / config["revision"] / "samples"
manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
assert manifest["encoder_config"] == config
for name in ("sample_texts.json", "sample_vectors.npy"):
    with (folder / name).open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == manifest["files_sha256"][name]
samples = json.loads((folder / "sample_texts.json").read_text(encoding="utf-8"))["samples"]
assert manifest["row_ids"] == [sample["id"] for sample in samples]
expected = np.load(folder / "sample_vectors.npy", allow_pickle=False)
actual = encode([sample["text"] for sample in samples])
np.testing.assert_allclose(actual, expected, **manifest["comparison_tolerance"])
print("Reference vectors match:", actual.shape)
PY
```

Sai số so sánh ban đầu là `atol=1e-5`, `rtol=1e-4`, đã dùng cho kiểm thử chạy
riêng từng câu và theo lô trên Windows. Cần kiểm chứng thêm trên Docker Linux.
Nếu khác biệt, lưu kết quả và môi trường để điều tra trước khi đổi dung sai.

## Kiểm thử

Trước khi chọn backend ONNX, kiểm tra pooling và so sánh trên bộ PyTorch đã xuất.

```bash
./.venv/Scripts/python.exe -m pytest tests/test_onnx_pooling.py -q
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./.venv/Scripts/python.exe -m training.compare_encoder_samples
```

Lệnh so sánh dùng ONNX Runtime CPU trực tiếp, áp dụng mean pooling theo attention
mask rồi chuẩn hóa L2. Script kiểm tra mã tệp theo manifest, giữ nguyên bộ tham
chiếu và lưu `samples_onnx_comparison.json` trong thư mục phiên bản encoder.
`Vectors match: True` chỉ xác nhận độ khớp trên 6 câu mẫu với dung sai trong
manifest. Cần thử thêm đầu vào dài, kích thước lô, Windows và Docker trước khi
chọn backend. Đây chưa phải phép đo tốc độ, RAM hay chất lượng truy xuất FAQ.

Để kiểm tra thêm thứ tự, chạy từng câu, padding và cắt câu dài, chạy riêng bài
kiểm thử sau. Bài này nạp cả hai mô hình trong một tiến trình để đối chiếu kết
quả. Không dùng tài nguyên hoặc thời gian của nó làm benchmark hai backend.

```bash
AI_TEST_REAL_ENCODER=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./.venv/Scripts/python.exe -m pytest tests/test_onnx_encoder_real.py -q
```

```bash
AI_TEST_REAL_ENCODER=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./.venv/Scripts/python.exe -m pytest tests/test_encoder.py tests/test_encoder_real.py tests/test_minilm.py -q
```

`test_encoder.py` kiểm tra bằng mô hình giả, gồm khởi tạo đồng thời và thử lại sau
lỗi nạp. `test_encoder_real.py` dùng trọng số thật và chỉ chạy khi bật biến môi
trường trên. Kiểm thử khởi tạo đồng thời chưa chứng minh hiệu năng suy luận đồng
thời với trọng số thật. `test_minilm.py` là kiểm thử giao diện hiện có của Huy.

## Chuẩn bị môi trường Docker Linux

`Dockerfile.encoder` là môi trường thử riêng, dùng Python 3.13 và các thư viện CPU.
`Dockerfile.encoder.dockerignore` chỉ cho phép mã, cấu hình encoder, các file
requirements và câu mẫu vào image. Trọng số, `.venv`, thông tin kết nối và báo cáo
được giữ ngoài image. Dockerfile triển khai của Huy và cấu hình Neon giữ nguyên.

Từ `services/ai/`, build image bằng Git Bash.

```bash
docker build -f Dockerfile.encoder -t hqh-ai-encoder:local .
```

Lần build đầu cần mạng để tải image Python và thư viện. Bước này chưa tải thêm
trọng số hay chạy benchmark. Sau khi build thành công, kiểm tra môi trường Linux.

```bash
docker run --rm --network none hqh-ai-encoder:local python -c "import sys, torch, onnxruntime; from pathlib import Path; print(sys.version); print(torch.__version__); print(onnxruntime.__version__); print('CUDA:', torch.version.cuda); print('Config:', Path('app/ml/encoder-config.json').is_file())"
```

Kết quả cần có Python 3.13, PyTorch CPU, ONNX Runtime và `Config: True`. Lệnh
kiểm tra này import cả hai engine, chưa dùng để lấy số liệu RAM hoặc tốc độ.
Khi đo, mỗi container chỉ khởi tạo một backend và gắn trọng số từ ổ đĩa.

## Đo sơ bộ từng backend trên Windows

Mỗi lệnh sau chạy một backend trong tiến trình mới. Dùng cùng 6 câu mẫu, cùng
thứ tự, một câu mỗi lượt và một luồng suy luận. Script nạp trước mô hình, ghi
thời gian khởi tạo gồm cả import, ghi lượt đầu, làm nóng thêm 20 lượt rồi đo 200
lượt. Ghi cả thời gian và số lượt lỗi. Lưu dữ liệu thô, phiên bản và cấu hình máy.

```bash
./.venv/Scripts/python.exe -m pytest tests/test_benchmark_encoder.py -q
./.venv/Scripts/python.exe -m training.benchmark_encoder --backend pytorch --run-id windows-1
./.venv/Scripts/python.exe -m training.benchmark_encoder --backend onnx --run-id windows-1
```

Kết quả nằm trong `artifacts/benchmarks/encoder/`. Dùng `windows-2` và `windows-3`
khi lặp phép đo, mỗi lần trong tiến trình mới. Script từ chối ghi đè báo cáo cũ.
Không chạy hai backend cùng lúc hoặc thay điều kiện tải máy giữa hai lượt đo.

p95 lấy giá trị thứ 190 trong 200 thời gian đã sắp tăng. Thời gian một lượt gồm
tiền xử lý, suy luận, pooling, chuẩn hóa và kiểm tra vector. Tốc độ thành công
tính trên tổng thời gian các lời gọi, gồm cả lượt lỗi. CPU được ghi bằng số giây
CPU tiến trình đã dùng trong phần đo. RAM trên Windows là peak working set của
tiến trình, bao gồm import, nạp mô hình, làm nóng và suy luận. Trên Linux, script
hiện lấy mẫu RSS mỗi 10 ms nên có thể bỏ sót đỉnh ngắn.

### Các lượt đã ghi nhận trên máy của Hưng

| Môi trường và mã lượt | Backend | p50 (ms) | p95 (ms) | Đỉnh (MiB) | Sau đo (MiB) | Lỗi |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Windows, `windows-diagnostic-1` | PyTorch | 29,531 | 46,917 | 1.146,6 | 1.097,9 | 0/200 |
| Windows, `windows-diagnostic-1` | ONNX | 25,681 | 48,540 | 1.322,7 | 961,1 | 0/200 |
| Docker Linux, `docker-1` | PyTorch | 32,197 | 51,753 | 813,6 | 813,6 | 0/200 |
| Docker Linux, `docker-1` | ONNX | 16,908 | 45,576 | 1.385,3 | 1.030,5 | 0/200 |

Tên tệp báo cáo là `<backend>-<mã lượt>.json`. Các lần chạy ONNX đều import cả Torch. Với sáu câu mẫu, cosine nhỏ nhất là 0,999999940 và sai số tuyệt đối lớn nhất là 1,2665987 × 10⁻⁷. Docker đã qua 9 kiểm thử hai backend với trọng số thật. Trong lần đo Docker này, PyTorch có RAM đỉnh thấp hơn, ONNX có p95 thấp hơn. Giữ PyTorch cho thử nghiệm hiện tại. Số đo một câu mỗi lượt chưa đại diện cho tải theo lô hay toàn dịch vụ có chỉ mục.

Từ bản script đo số 2, báo cáo có thêm `memory_stages` với RSS tại năm mốc,
từ trước khởi tạo đến sau 200 lượt đo. Mỗi mốc ghi cả peak working set khi có
và các module engine đã import. Module `torch` xuất hiện không có nghĩa đã nạp
trọng số PyTorch. Dữ liệu này giúp điều tra phần RAM do import, khởi tạo và suy
luận. Giữ nguyên RAM đỉnh của toàn tiến trình khi đối chiếu tiêu chí nhóm.

Khi cần điều tra, dùng run-id mới cho cả hai backend và chạy tuần tự.

```bash
./.venv/Scripts/python.exe -m training.benchmark_encoder --backend pytorch --run-id windows-diagnostic-1
./.venv/Scripts/python.exe -m training.benchmark_encoder --backend onnx --run-id windows-diagnostic-1
```
