# rankslo-lab — Prune giữ thứ tự và giới hạn của SLO tổng hợp, census đồ chơi exact

Mô hình đồ chơi tự định nghĩa tường minh, lấy cảm hứng từ abstract của
*Rank-Preserving Pruning and the Limits of Aggregate SLOs in
Deadline-Constrained Multi-Evidence Retrieval* (Lin Huang, Yujuan Tan,
Weisheng Li, Lixiang Zeng, Kun Yang, Suihan Xiao; arXiv:2612.36494,
nộp 22/12/2026). **Chỉ đọc abstract** — lab này không tái lập cơ chế,
chứng minh hay số liệu replay của tác giả; mọi định nghĩa dưới đây là
của lab.

## Mô hình

- **Xếp hạng hai giai đoạn:** ứng viên có điểm giai đoạn 1 `a` và hỗ
  trợ liên mô hình `b`; điểm cuối chưa prune `a+b`, đã prune
  `a+min(b,cap)`. Census exact mọi `a,b ∈ {0..3}^4`, phá hoà theo chỉ số.
- **Transfer trùng:** một mảnh bằng chứng được chuyển `c` bản, mỗi bản
  hỏng độc lập xác suất `q`; prune còn 1 bản tiết kiệm `c−1` transfer
  nhưng thành công đổi `1−q^c → 1−q` (Fraction exact).
- **Cận SLO tổng hợp:** cohort chiếm tỉ lệ `f`, tỉ lệ đúng hạn tổng
  hợp `s` ⇒ cohort ≥ `max(0,(s−(1−f))/f)`, và cận này sắc (cấu trúc
  dồn mọi thất bại vào cohort đạt đúng cận).
- **Lập lịch deadline batch exact:** request có thời gian còn lại `r`,
  công việc `w` (số transfer bằng chứng), một server, chỉ tính khi
  **toàn bộ** bằng chứng xong trước deadline. Chiến lược FIFO / EDF /
  cổng thời gian còn lại (gate) / controller nhận việc theo dự báo khả
  thi / tối ưu tập con (brute force).
- **Mô phỏng slot có seed (float, ghi rõ):** request đến ngẫu nhiên,
  cohort chặt 4% còn 3–8 slot, cohort lỏng 40–120 slot, bằng chứng
  2–4 mảnh cộng 0–3 transfer trùng; prune xoá transfer trùng; tuỳ chọn
  capacity thích ứng (server thứ hai khi có cohort chặt chờ) và sai số
  dự báo của controller.
- **Cửa sổ giám sát:** census exact chuỗi vi phạm nhị phân, so tỉ lệ
  vi phạm tối đa cửa sổ aligned (căn theo mốc) với sliding (trượt).

Chạy test: `python3 -m unittest discover -s tests` (21 test, ~7 giây).
Benchmark 8 bảng: `python3 -m benchmarks.bench` (~12 giây).
Thư viện chuẩn thuần.

## Phát hiện chính (số liệu từ benchmark)

- **Cap hỗ trợ phá thứ tự thường xuyên, top-k bền hơn thứ tự đầy đủ.**
  Census cap=1: thứ tự giữ nguyên 41,35%, tập top-2 giữ 65,51%; ngay
  cả khi cap thực sự chạm (có `b>cap`) thứ tự vẫn giữ 37,44% — cap
  không tự nó phá xếp hạng, khoảng cách điểm mới quyết định. Cap=2:
  thứ tự 72,37%, top-2 85,93%.
- **Điều kiện margin là tương đương exact, không chỉ đủ.** Thứ tự được
  giữ ⟺ mọi cặp (i trên j theo thứ tự đã cap) có khoảng cách điểm đã
  cap vượt phần hỗ trợ vượt cap của j trừ của i (kèm chăm sóc phá hoà
  chỉ số). Census cap=0/1/2: 0 trường hợp lệch hai chiều. Kiểm tra
  điều kiện này rẻ hơn nhiều so với xếp hạng lại toàn bộ, và nó cho
  biết chính xác cặp nào sẽ lật.
- **Prune transfer trùng đánh đổi độ tin cậy lấy thời gian, và phần
  độ tin cậy mất đi bão hoà nhanh:** q=1/10, 2 bản cho 99,00% so 90,00%
  một bản (+9 điểm cho 1 transfer thêm), bản thứ ba chỉ +0,90 điểm.
  Prune từ 2 xuống 1 là bước đắt nhất về độ tin cậy; prune từ 5 xuống
  2 gần như miễn phí.
- **SLO tổng hợp gần như không nói gì về cohort nhỏ.** Cohort 4%:
  SLO tổng 95% ⇒ cận cohort đúng 0%; phải tới SLO 99% cận mới lên
  75,00%, 99,9% mới 97,50%. Cohort 10% ở SLO 95% chỉ bảo đảm 50,00%.
  Cận sắc: tồn tại phân bổ thất bại đạt đúng cận, nên đây không phải
  lỏng lẻo của phép chứng minh — muốn bảo đảm cohort phải đo cohort.
- **Gate đạt SLO tổng bằng cách hy sinh toàn bộ cohort.** Mô phỏng:
  gate tổng 95,55% (qua SLO 95%) nhưng cohort chặt **0,00%**; FIFO
  tổng 97,00% cohort 33,67%. Trong census batch, gate thắng FIFO về
  tổng khi chưa prune (75,58% so 70,39%) nhưng sau prune FIFO vượt
  gate (79,50% so 75,61%) trong khi cohort của gate vẫn 0 — prune làm
  gate mất luôn lý do tồn tại.
- **Controller ≈ EDF, capacity thích ứng mới là bước nhảy** (khớp
  hướng kết luận trong abstract, ở mô hình đồ chơi này): cohort
  controller 69,76% so EDF 69,67% — nhận việc theo dự báo không thêm
  gì khi thứ tự phục vụ đã là EDF; EDF + capacity thích ứng lên
  98,42%, cộng prune đạt 100,00% cohort và 99,90% tổng. Trong census
  batch controller sát tối ưu tập con (tổng 87,33% so 87,58%, cohort
  48,41% so 49,43%) — phần còn thiếu là chọn tập con, không phải thứ tự.
- **Prune cứu cohort mạnh hơn cứu tổng:** FIFO cohort 33,67% → 80,80%
  khi prune (tổng chỉ 97,00% → 99,12%); EDF cohort 69,67% → 94,62%.
  Transfer trùng ăn đúng phần thời gian mà cohort chặt không có.
- **Dự báo bi quan hại, dự báo lạc quan gần như miễn phí:** controller
  nhân ước lượng công việc ×2 làm cohort tụt 69,76% → 20,32% (từ chối
  oan request khả thi); ×0,5 chỉ mất 0,19 điểm cohort vì EDF vẫn phục
  vụ theo deadline. Bất đối xứng: thà nhận thừa còn hơn từ chối oan,
  khi thứ tự phục vụ đã đúng.
- **Tải tăng, tổng giữ được lâu hơn cohort nhiều:** p=0,10→0,22, FIFO
  tổng 97,98% → 93,90% nhưng cohort 55,46% → 9,49%; controller cohort
  gần như phẳng (71,83% → 67,94%). SLO tổng là chỉ báo trễ của sụp đổ
  cohort.
- **Cửa sổ aligned che giấu vi phạm trượt:** census n=20, w=5, ngưỡng
  20%: 66,74% chuỗi qua mọi cửa sổ aligned vẫn có cửa sổ sliding hỏng;
  tỉ lệ sliding/aligned tối đa đúng 2 (cửa sổ trượt vắt tối đa hai khối
  aligned, và cấu trúc dồn vi phạm qua một biên đạt đúng 2).

## English summary

Toy exact-census lab inspired only by the abstract of Huang et al.
(arXiv:2612.36494); no author mechanism or numbers are reproduced.
Two-stage ranking with capped cross-model support, duplicate evidence
transfers, a sharp aggregate-SLO cohort bound, exact batch deadline
scheduling (FIFO/EDF/gate/controller/optimal subset), a seeded slot
simulation with a 4% tight-deadline cohort, and aligned-vs-sliding
monitoring-window census. Findings: capping support preserves the full
order only 41% of the time at cap 1 (top-2 set 66%), and a pairwise
margin condition is exactly equivalent to preservation (0 census
mismatches); a 95% aggregate SLO implies a 0% guarantee for a 4%
cohort, and the bound is sharp; a remaining-time gate meets the
aggregate SLO (95.55%) while delivering 0% to the tight cohort;
the admission controller matches EDF (cohort 69.76% vs 69.67%) while
adaptive capacity jumps to 98.42% and pruning duplicates rescues the
cohort far more than the aggregate (FIFO cohort 33.67% → 80.80%);
pessimistic forecasts hurt badly (cohort 20.32% at 2x) while
optimistic ones are nearly free; 66.74% of sequences passing every
aligned monitoring window still fail a sliding window, with worst
sliding/aligned ratio exactly 2.

## Giới hạn

Chỉ đọc abstract; điểm rời rạc 4 mức và phá hoà theo chỉ số tạo artefact
đã ghi rõ; mô phỏng slot là float có seed với phân phối tự chọn (cohort
chặt 4%, deadline/work rời rạc), không phải replay HTTP thật; controller
trong lab chỉ kiểm tra khả thi EDF đơn giản, không phải controller của
tác giả; census batch nhỏ (n=9) và tối ưu tập con brute force. Hướng
v0.2: đọc toàn văn đối chiếu điều kiện giữ thứ tự/cận sắc thật, điểm
liên tục, nhiều server và bằng chứng một phần có giá trị, biên nhận
client kiểm toán cửa sổ, capacity thích ứng có chi phí, cohort theo
thời gian còn lại liên tục thay hai lớp.
