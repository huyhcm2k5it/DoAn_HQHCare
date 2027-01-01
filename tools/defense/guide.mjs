import { cases } from './scenarios.mjs';

// Whitelist fields for the portable guide, never embed the journal or credentials.
const esc = (value) =>
  String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
const copy = (label, value) =>
  '<button data-value="' +
  esc(value) +
  '" title="' +
  esc(value) +
  '">' +
  esc(label) +
  ' ↗</button>';

export function guide(batch, accounts) {
  const base = 'http://127.0.0.1:' + (batch.webPort === 15173 ? 15173 : 5173) + '/';
  const route = (label, path) => copy(label, base + path);
  const list = Object.keys(cases).filter((id) => batch.records[id]?.done);
  const sections = list
    .map((id) => {
      const { name, steps: s } = batch.records[id];
      const expiresAt = id === 'held' ? s.hold?.expiresAt : batch.records[id].expiresAt;
      const deadline = expiresAt
        ? '<p data-expiry="' +
          esc(expiresAt) +
          '">Hết hạn lúc ' +
          new Date(expiresAt).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' }) +
          ' (giờ Việt Nam)</p>'
        : '';
      const [role, title] = cases[id].split(' • ');
      const charge = s.MED_HOLD || s.LAB_ORDER || s.APPOINTMENT;
      const actions = [];
      if (id === 'confirmed') actions.push(route('Tiếp nhận', 'staff/reception?tab=r03'));
      if (['waiting', 'published'].includes(id))
        actions.push(
          route('Bàn khám', 'doctor/clinical'),
          route(
            'Hàng đợi',
            'staff/reception?tab=r04&doctorId=' +
              batch.doctorId +
              '&ticketType=' +
              (id === 'published' ? 'RETURN' : 'FIRST'),
          ),
        );
      if (id === 'profile')
        actions.push(route('Đặt lịch', 'patient/appointments/new?patientId=' + s.patientId));
      if (id === 'complete' || id === 'noRx')
        actions.push(route('Bệnh án BN', 'patient/medical-records?patientId=' + s.patientId));
      if (s.refund)
        actions.push(route('Hoàn tiền', 'staff/cashier?tab=refunds&refundId=' + s.refund.id));
      if (s.rx) actions.push(route('Quầy thuốc', 'staff/pharmacy/prescriptions/' + s.rx.id));
      if (s.orderId)
        actions.push(
          route('Xét nghiệm', 'staff/diagnostic'),
          copy('Tìm XN ' + s.orderId.slice(0, 8), s.orderId.slice(0, 8)),
        );
      if (s.FIRSTVisit)
        actions.push(
          route('Bác sĩ khám', 'doctor/clinical?visitId=' + s.FIRSTVisit),
          route('Kê đơn', 'doctor/treatment?visitId=' + s.FIRSTVisit),
        );
      if (charge)
        actions.push(
          route('Thu ngân', 'staff/cashier?chargeId=' + charge),
          route('Viện phí BN', 'patient/billing?patientId=' + s.patientId + '&chargeId=' + charge),
        );
      if (s.appointmentId)
        actions.push(route('Lịch BN', 'patient/appointments/' + s.appointmentId));
      const codes = {
        'Hồ sơ': s.patientId,
        Lịch: s.appointmentId,
        Vé: s.RETURN?.ticketId || s.ticket?.ticketId,
        'Lượt khám': s.FIRSTVisit,
        'Chỉ định': s.orderId,
        Mẫu: s.secondSample?.barcode || s.specimen?.barcode,
        Toa: s.rx?.id || s.draft?.id,
        'Phí khám': s.APPOINTMENT,
        'Phí xét nghiệm': s.LAB_ORDER,
        'Tiền thuốc': s.MED_HOLD,
        'Khoản hoàn': s.refund?.id,
        'Giữ chỗ': id === 'held' && s.hold?.holdId,
      };
      const rows = Object.entries(codes)
        .filter(([, v]) => v)
        .map(([k, v]) => '<div>' + k + ' ' + copy(v, v) + '</div>')
        .join('');
      const hint = {
        published: 'Nhận lại vé trước khi ký kết luận.',
        returned: 'Đã nhận lại vé. Mở phần kê đơn.',
        review: 'Dùng tài khoản duyệt ở tab 3.',
        held: 'Giữ chỗ ở máy chủ, có hạn 10 phút. Đặt mới trên giao diện bằng ca profile.',
        unpaid: 'Lịch chờ thanh toán có hạn 10 phút.',
        drugFee: 'Giữ thuốc có hạn 15 phút.',
      }[id];
      return (
        '<article data-role="' +
        esc(role) +
        '"><small>' +
        esc(role) +
        ' · ' +
        id +
        '</small><h2>' +
        esc(title) +
        '</h2><div class="name">' +
        copy(name, name) +
        '</div>' +
        (hint ? '<p>' + hint + '</p>' : '') +
        deadline +
        actions.join('') +
        '<details><summary>Mã tra cứu</summary>' +
        rows +
        '</details></article>'
      );
    })
    .join('');
  return `<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>HQH Care · Tra cứu ca demo</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f6fa;color:#102f48;font:16px/1.5 system-ui}header{background:#10314b;color:white;padding:26px 5%}h1,h2,p{margin:0 0 10px}h1{font-size:28px}h2{font-size:19px;line-height:1.35;margin-top:8px}small{font-weight:700;color:#097775}header small{color:#85ded5}nav{padding:14px 5%;background:white;position:sticky;top:0;box-shadow:0 1px 5px #102f481a}input,select,button{font:inherit;border-radius:7px;padding:8px 10px;border:1px solid #c8d8e2;background:white;color:inherit;max-width:100%}input{width:min(400px,100%)}button{background:#e7f3fc;color:#085c85;border:none;cursor:pointer;font-size:14px;font-weight:600;margin:3px 5px 3px 0;overflow-wrap:anywhere}button:hover{background:#c6e6fe}.name button{background:#e1f5ef;color:#116757}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:16px;padding:20px 5%}article{background:white;padding:20px;border-radius:13px;border:1px solid #d5e4ea;min-width:0}summary{cursor:pointer;font-weight:600;margin-top:10px;font-size:14px}article p{color:#9d4900;font-size:14px}output{color:#105f59;margin-left:12px;font-size:14px}details button{font-size:12px}header p{font-size:15px}header strong{color:#91eadd}
</style><header><small>HQH CARE / ${esc(batch.id)}</small><h1>Tra cứu ${list.length} ca demo</h1>
<p>Tab 1 · Bệnh nhân <strong>${accounts.patient}</strong> &nbsp; Tab 2 · Bác sĩ <strong>${accounts.doctor}</strong> &nbsp; Tab 3 · Nhân viên <strong>${accounts.staff}</strong> hoặc người duyệt <strong>${accounts.reviewer}</strong></p>
<p>Bấm nút để sao chép địa chỉ hoặc mã, rồi dán vào đúng tab đã đăng nhập. Dữ liệu ghi tại thời điểm tạo ca. Kiểm tra hạn giữ trước khi demo.</p>
${route('Đăng nhập', 'login')}${route('Thông báo', 'notifications')}${route('Báo cáo', 'staff/admin/reports')}${route('Kho thuốc', 'staff/pharmacy/stock')}</header>
<nav><input placeholder="Tìm tên, mã hoặc trạng thái" aria-label="Tìm kiếm"> <select aria-label="Vai trò"><option value="">Tất cả vai trò</option></select><output aria-live="polite"></output></nav><main>${sections}</main>
<script>
function showExpiry(){for(const el of document.querySelectorAll('[data-expiry]'))if(Date.parse(el.dataset.expiry)<=Date.now()&&!el.dataset.past){el.dataset.past='1';el.textContent='Đã hết hạn · '+el.textContent;el.style.fontWeight='bold'}}
showExpiry();setInterval(showExpiry,15000);
const cards=[...document.querySelectorAll('article')],q=document.querySelector('input'),pick=document.querySelector('select'),note=document.querySelector('output');
for(const role of new Set(cards.map(c=>c.dataset.role)))pick.add(new Option(role,role))
function fold(t){return t.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replaceAll('đ','d')}
q.oninput=pick.onchange=()=>{for(const c of cards)c.hidden=!!((pick.value&&pick.value!==c.dataset.role)||!fold(c.textContent).includes(fold(q.value.trim())));note.value=cards.filter(c=>!c.hidden).length+' ca'}
document.addEventListener('click',async e=>{const text=e.target.dataset.value;if(!text)return;try{await navigator.clipboard.writeText(text);note.value='Đã sao chép '+e.target.textContent.slice(0,26)}catch{window.prompt('Sao chép bằng Ctrl+C',text)}})
</script></html>`;
}
