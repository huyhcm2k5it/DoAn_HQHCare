# HQH Care — Design System Specification (v2)

> **Phong cách mục tiêu:** Premium Healthcare SaaS · Modern Minimalism · Clean Professional UI
> **Nền tảng kỹ thuật:** React 19 · TypeScript 5.9 · React Router 7 · Vite 8 · Lucide React · CSS Variables Architecture (`src/shared/ui/tokens.css` + `primitives.css`).

---

## 1. Nguồn tham chiếu & Nguyên tắc thiết kế

1. **shadcn/ui** (Design Tokens & Composable Blocks):
   - Toàn bộ màu sắc, bán kính, đổ bóng và trạng thái tương tác quản lý qua CSS Variables thuần (`:root`), không phụ thuộc runtime CSS-in-JS.
   - Bố cục Dashboard/Sidebar theo mô hình composable: Sidebar trắng tối giản + nội dung chính thoáng rộng + hairline border `1px`.
2. **Untitled UI React** (Modern SaaS Typography, Tables & Badges):
   - Thang khoảng cách chuẩn `4px / 8px`, tối ưu mật độ dữ liệu cho màn hình nghiệp vụ mà vẫn dễ quét.
   - Bảng dữ liệu header `#F8FAFB`, đường kẻ mảnh, `font-variant-numeric: tabular-nums` cho mọi con số/giờ/số tiền.
   - Badge dạng pill có chấm trạng thái (`dot`) hoặc nền pastel tương phản cao.
3. **NHS Service Manual Design System** (Healthcare Accessibility & Trust):
   - Đạt chuẩn tương phản **WCAG 2.1 AA** (≥ 4.5:1 cho text thường, ≥ 3:1 cho text lớn & thành phần tương tác).
   - Mọi vùng bấm tương tác tối thiểu `40px–44px`; focus ring rõ ràng (`:focus-visible`).
   - Xử lý lỗi biểu mẫu trung thực: không xóa dữ liệu người dùng vừa nhập, hiển thị thông báo lỗi rõ ràng kèm mã tra cứu (`correlationId`) và nút thử lại khi phù hợp.
   - **Không tạo dữ liệu giả** (không chèn chỉ số sinh hiệu/huyết áp/nhịp tim minh họa giả khi backend chưa có API).
4. **Anhngu24h.com & Mobbin Healthcare Patterns**:
   - Điều hướng trực quan 1 chạm ngay màn hình đầu cổng Bệnh nhân (Hero sáng thoáng + dải truy cập nhanh + thẻ lịch hẹn thực + chuyên khoa thực từ Catalog).

---

## 2. Color Tokens (`src/shared/ui/tokens.css`)

| Nhóm                 | Token                                  | Giá trị                                                          | Ứng dụng                                              |
| -------------------- | -------------------------------------- | ---------------------------------------------------------------- | ----------------------------------------------------- |
| **Brand Primary**    | `--primary` (`--brand-600`)            | `#0D8A7B`                                                        | CTA chính, tab active, active sidebar pill, icon nhấn |
| **Brand Hover**      | `--primary-hover` (`--brand-700`)      | `#0A7064`                                                        | Trạng thái hover CTA chính                            |
| **Brand Tint**       | `--primary-light` (`--brand-50`)       | `#E8F7F4`                                                        | Nền active nhẹ, pastel icon box, badge thông tin      |
| **Hero Surface**     | `--hero-surface`                       | `linear-gradient(128deg, #FFFFFF 0%, #EFFAF7 52%, #D8F2EC 100%)` | Nền Hero cổng bệnh nhân sáng thoáng                   |
| **Page Canvas**      | `--bg-page`                            | `#F5F9F8`                                                        | Nền tổng thể toàn ứng dụng                            |
| **Card Surface**     | `--surface`                            | `#FFFFFF`                                                        | Nền thẻ, bảng, form, sidebar, header                  |
| **Hairline Border**  | `--line`                               | `#E2ECE9`                                                        | Viền 1px tinh tế cho card, input, table               |
| **Primary Ink**      | `--navy`                               | `#0F172A`                                                        | Tiêu đề, số liệu, text chính (tương phản > 12:1)      |
| **Secondary Ink**    | `--ink-secondary`                      | `#334155`                                                        | Nội dung bảng, nhãn phụ quan trọng                    |
| **Muted Ink**        | `--muted`                              | `#64748B`                                                        | Mô tả phụ, timestamp, metadata                        |
| **Semantic Success** | `--tone-success` / `--tone-success-bg` | `#059669` / `#ECFDF5`                                            | Đã xác nhận, bình thường, đã thu, sẵn sàng            |
| **Semantic Info**    | `--tone-blue` / `--tone-blue-bg`       | `#2563EB` / `#EFF6FF`                                            | Đang xử lý, lịch hẹn, thông tin                       |
| **Semantic Warning** | `--tone-warning` / `--tone-warning-bg` | `#D97706` / `#FEF3C7`                                            | Chờ thanh toán, cần chú ý, sắp hết tồn                |
| **Semantic Danger**  | `--tone-danger` / `--tone-danger-bg`   | `#DC2626` / `#FEF2F2`                                            | Hủy, lỗi, thiếu thuốc, bất thường                     |
| **Semantic AI**      | `--tone-violet` / `--tone-violet-bg`   | `#7C3AED` / `#F3E8FF`                                            | Trợ lý AI, tư vấn sức khỏe thông minh                 |

---

## 3. Typography Scale

- **Font Stack:** `'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`
- **Monospace:** `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace` (mã phiếu, UUID chi tiết, correlation ID)
- **Scale:**
  - **Hero Display (`h1` Portal):** `clamp(28px, 3.2vw, 40px)` · weight `800` · line-height `1.15` · tracking `-0.03em`
  - **Page Title (`h1` Workspace):** `24px–26px` · weight `700` · line-height `1.28` · tracking `-0.02em`
  - **Section Title (`h2`):** `17px–18px` · weight `700` · line-height `1.35` · tracking `-0.015em`
  - **Card Title (`h3`):** `15px` · weight `650` · line-height `1.4`
  - **Body:** `14px` · weight `400` · line-height `1.55`
  - **Label / UI Control:** `13px` · weight `600` · line-height `1.4`
  - **Caption / Meta:** `12px` · weight `500` · line-height `1.45`
  - **KPI Metric:** `24px–30px` · weight `700` · `font-variant-numeric: tabular-nums`

---

## 4. Spacing, Radii & Elevation

- **Spacing Grid:** Bội số `4px` (`4, 8, 12, 16, 20, 24, 32, 40`).
- **Radii:**
  - Input / Button / Select: `--radius-control` (`10px`)
  - Compact Panel / KPI / Dropdown: `--radius-panel` (`14px`)
  - Main Card / Table Container / Modal: `--radius-card` (`16px`)
  - Hero Banner: `--radius-hero` (`22px`)
  - Pill / Badge / Segmented Tab: `--radius-pill` (`999px`)
- **Elevation (Modern Minimalism — phẳng nhẹ, không lạm dụng bóng đậm):**
  - Card mặc định: `0 1px 3px rgba(15,23,42,0.04), 0 4px 14px rgba(15,23,42,0.035)`
  - Card hover: `0 8px 24px rgba(13,138,123,0.10), 0 2px 6px rgba(15,23,42,0.04)`
  - Dropdown/Popover: `0 12px 32px rgba(15,23,42,0.12)`
  - Modal/Dialog: `0 24px 60px rgba(15,23,42,0.22)`

---

## 5. Kiến trúc Layout theo Vai trò (Role-Based Shells)

| Vai trò                                                                               | Shell Class      | Điều hướng                                                                                                                                                                             | Nội dung chính                                                                                                                                                        |
| ------------------------------------------------------------------------------------- | ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Bệnh nhân (`PATIENT`) & Khách**                                                     | `.patient-shell` | **Top Navbar 1 hàng** (`68px`, trắng, border đáy `1px`, logo trái — link chính giữa có gạch chân teal khi active — chuông & tài khoản/Đăng nhập phải; gom vào nút `Menu` ở `≤ 1080px`) | Trang chủ Hero mint sáng + Quick Actions + Lịch khám sắp tới + Chuyên khoa thực; các trang Đặt lịch, Hồ sơ, Kết quả, Đơn thuốc, Viện phí căn giữa `max-width: 1320px` |
| **Bác sĩ (`DOCTOR`)**                                                                 | `.doctor-shell`  | **Left Sidebar `232px`** trắng tối giản, mục đang chọn dạng **pill teal đặc `#0D8A7B`** + Top bar `60px`                                                                               | Master-detail hàng chờ bệnh nhân + bàn khám lâm sàng / chỉ định & kê đơn                                                                                              |
| **Nhân viên vận hành (`RECEPTION`, `LAB_TECH`, `LAB_REVIEW`, `CASHIER`, `PHARMACY`)** | `.staff-shell`   | **Left Sidebar `232px`** trắng tối giản (active pill `#0D8A7B`) + Top bar `60px` có `WorkspaceSwitcher` khi đa quyền                                                                   | Màn hình vận hành mật độ cao: KPI gọn, segmented filter tabs, bảng dữ liệu `tabular-nums`, hộp thoại xử lý tại chỗ                                                    |
| **Quản trị (`ADMIN`)**                                                                | `.admin-shell`   | **Left Sidebar `232px`** (hoặc top bar + `AdminNav` đồng bộ) màu `#0D8A7B`                                                                                                             | Tổng quan vận hành, Phiên bản giá, Ca khám, Nhân viên & quyền, Nhật ký kiểm toán, Báo cáo doanh thu                                                                   |

---

## 6. Shared UI Primitives (`src/shared/ui/`)

- `tokens.css`: Toàn bộ CSS Variables toàn cục.
- `primitives.css`: Class chuẩn hóa cho `.hqh-btn`, `.hqh-card`, `.hqh-badge`, `.hqh-skeleton`, `.hqh-breadcrumb`, `.hqh-toast`.
- `Button.tsx`, `Card.tsx`, `Badge.tsx`, `Skeleton.tsx`: React primitive components tái sử dụng.
- `EmptyState.tsx`, `ErrorPanel.tsx`, `Loading.tsx`, `AdminPage.tsx`: Các trạng thái chuẩn hóa dùng chung toàn ứng dụng.
