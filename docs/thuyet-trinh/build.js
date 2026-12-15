const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const Lu = require("react-icons/lu");
const SKILL = "/Users/minhdang_work/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/5045b9f0-f289-4a03-9da2-77d334c49e25/b5dfdda8-c334-42e2-823f-540403e76862/skills/pptx";
const { applyTheme } = require(path.join(SKILL, "scripts/apply_theme.js"));

const OUT = process.argv[2];
const PNG = path.join(__dirname, "img") + "/";
const TABLE = { valign: "middle", border: { type: "solid", color: "A9CBBF", pt: 0.75 }, margin: [0.04, 0.1, 0.04, 0.1] };
const SPEECH = JSON.parse(fs.readFileSync(path.join(__dirname, "speech.json"), "utf8"));

const THEME = {
  name: "Kho vat tu",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2422", lt1: "FFFFFF", dk2: "1F3B36", lt2: "EEF3F1",
    accent1: "2F7D6D", accent2: "D9922E", accent3: "B8483A", accent4: "4F6D7A",
    accent5: "A9CBBF", accent6: "6B7672", hlink: "2F7D6D", folHlink: "4F6D7A",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = "Quản lý cửa hàng vật liệu xây dựng";
pres.author = "Lê Minh Đăng, Bùi Quang Huy";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const W = 13.333, M = 0.6, CW = W - 2 * M;

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "TIEU_DE",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.2, w: 11.5, h: 1.3, fontSize: 48, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "lead", type: "body", x: M, y: 3.65, w: 10.5, h: 1.0, fontSize: 20, color: C.accent5, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "NOI_DUNG",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.4, w: CW, h: 0.75, fontSize: 32, bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "lead", type: "body", x: M, y: 1.15, w: CW, h: 0.45, fontSize: 16, color: C.accent6, valign: "top", align: "left", margin: 0 }, text: "" } },
    { text: { text: "Quản lý cửa hàng vật liệu xây dựng v2 · Kiến trúc hướng dịch vụ", options: { x: M, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent6, valign: "top", margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.53, h: 0.3, fontSize: 10, color: C.accent6, align: "right", valign: "top", margin: 0 },
});

// ---------- helpers ----------
async function icon(name, hex, px = 256) {
  const Comp = Lu[name];
  if (!Comp) throw new Error("Không có icon " + name);
  const svg = RDS.renderToStaticMarkup(React.createElement(Comp, { color: "#" + hex, size: px, strokeWidth: 2 }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
const ICON_CACHE = {};
async function ic(name, hex) {
  const k = name + hex;
  if (!ICON_CACHE[k]) ICON_CACHE[k] = await icon(name, hex);
  return ICON_CACHE[k];
}
// icon trong vòng tròn: motif của cả deck
async function badge(slide, x, y, d, name, tone = "teal") {
  const fill = { teal: C.accent1, amber: C.accent2, red: C.accent3, dark: C.text2 }[tone];
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" }, objectName: "badge" });
  const p = d * 0.24;
  slide.addImage({ data: await ic(name, "FFFFFF"), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p, altText: name });
}
function numBadge(slide, x, y, d, n) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: C.accent1 }, line: { type: "none" } });
  slide.addText(String(n), { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: 16, bold: true, color: C.background1, margin: 0, isTextBox: true });
}
function card(slide, x, y, w, h, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill }, line: { type: "none" }, objectName: "card" });
}
function frame(slide, file, x, y, w, h, alt) {
  slide.addShape(pres.shapes.RECTANGLE, { x: x - 0.08, y: y - 0.08, w: w + 0.16, h: h + 0.16, fill: { color: C.background1 }, line: { color: HEX.accent5, width: 1 } });
  slide.addImage({ path: file, x, y, w, h, altText: alt });
}
function fit(file, maxW, maxH) {
  const meta = require("child_process").execSync(`sips -g pixelWidth -g pixelHeight "${file}"`).toString();
  const pw = +meta.match(/pixelWidth: (\d+)/)[1], ph = +meta.match(/pixelHeight: (\d+)/)[1];
  let w = maxW, h = (maxW * ph) / pw;
  if (h > maxH) { h = maxH; w = (maxH * pw) / ph; }
  return { w, h };
}
function txt(slide, text, opt) {
  slide.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 15, color: C.text1, valign: "top", paraSpaceAfter: 4 }, opt));
}
let idx = 0;
function newSlide(master, section, title, lead) {
  const s = pres.addSlide({ masterName: master, sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (lead) s.addText(lead, { placeholder: "lead" });
  s.addNotes(SPEECH[idx].text);
  idx++;
  return s;
}
const TH = (t) => ({ text: t, options: { bold: true, color: HEX.lt1 === "FFFFFF" ? C.background1 : C.background1, fill: { color: C.text2 } } });

function tbl(slide, rows, o) {
  const fs = o.fontSize || 14;
  const data = rows.map((r, i) => r.map((c, j) => ({
    text: c,
    options: i === 0
      ? { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: fs }
      : { color: C.text1, fill: { color: i % 2 ? C.background1 : C.background2 }, bold: j === 0, fontSize: fs,
          fontFace: (o.mono || []).includes(j) ? "Courier New" : undefined },
  })));
  slide.addTable(data, Object.assign({}, TABLE, { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH || 0.42 }));
}
function diagram(slide, file, x, y, maxW, maxH, alt, center = true) {
  const f = fit(PNG + file, maxW, maxH);
  frame(slide, PNG + file, center ? x + (maxW - f.w) / 2 : x, y, f.w, f.h, alt);
  return f;
}
async function iconRows(slide, rows, x, y, w, step, fs = 15) {
  for (let i = 0; i < rows.length; i++) {
    const yy = y + i * step;
    await badge(slide, x, yy, 0.5, rows[i][0], rows[i][2] || "teal");
    txt(slide, rows[i][1], { x: x + 0.7, y: yy - 0.04, w: w - 0.7, h: step - 0.08, fontSize: fs });
  }
}


// Khung bài: (1) đề tài là gì → (2) vấn đề đặt ra → (3) cách giải quyết → (4) bằng công cụ, code gì → (5) kết quả.
// Tiêu đề slide là câu khẳng định; các câu hỏi chỉ dùng để chọn nội dung, không đưa lên slide.
(async () => {
  const CT = 1.85, CB = 6.8;
  const PARTS = ["Đề tài", "Vấn đề", "Cách giải quyết", "Công cụ và code", "Kết quả"];

  // dải nhỏ góc trên phải: đang ở phần nào của bài
  function part(s, k) {
    const w = 0.95, x0 = W - M - PARTS.length * (w + 0.06) + 0.06;
    for (let i = 0; i < PARTS.length; i++) {
      const on = i === k;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x0 + i * (w + 0.06), y: 0.14, w, h: 0.24, rectRadius: 0.05,
        fill: { color: on ? C.accent1 : C.background2 }, line: { type: "none" } });
      s.addText(PARTS[i], { x: x0 + i * (w + 0.06), y: 0.14, w, h: 0.24, fontSize: 8.5, bold: on, align: "center", valign: "middle",
        color: on ? C.background1 : C.accent6, margin: 0, isTextBox: true });
    }
  }
  function slide(k, section, title, lead) {
    const s = newSlide("NOI_DUNG", section, title, lead);
    part(s, k);
    return s;
  }

  // 1. Tiêu đề
  pres.addSection({ title: "Đề tài" });
  {
    const s = pres.addSlide({ masterName: "TIEU_DE", sectionTitle: "Đề tài" });
    s.addText("Đồ án cuối kỳ · Kiến trúc hướng dịch vụ (SOA) · Phiên bản 2", { x: M, y: 1.5, w: 11, h: 0.4, fontSize: 16, color: C.accent2, bold: true, margin: 0, isTextBox: true });
    s.addText("Quản lý cửa hàng vật liệu xây dựng", { placeholder: "title" });
    s.addText("Quản lý mã hàng từ lúc đặt mua, lúc nằm trên kệ, tới lúc giao đúng tay khách", { placeholder: "lead" });
    s.addText([
      { text: "Môn 504070 · HK1/2026-2027", options: { breakLine: true } },
      { text: "Sinh viên: Lê Minh Đăng (520K0108) · Bùi Quang Huy (523V0002)" },
    ], { x: M, y: 5.6, w: 9, h: 0.9, fontSize: 16, color: C.background1, margin: 0, isTextBox: true, paraSpaceAfter: 6 });
    const icons = ["LuWarehouse", "LuBarcode", "LuTruck"];
    for (let i = 0; i < 3; i++) await badge(s, 9.9 + i * 0.95, 5.65, 0.75, icons[i], i === 1 ? "amber" : "teal");
    s.addNotes(SPEECH[idx++].text);
  }

  // 2. Đề tài và phạm vi
  {
    const s = slide(0, "Đề tài", "Đề tài: quản lý cửa hàng vật liệu xây dựng trên tám dịch vụ", "Cửa hàng bán vật liệu xây dựng, điện nước, có kho chứa hàng riêng. Trọng tâm của bài là quản lý mã hàng");
    const lw = 4.3;
    card(s, M, CT, lw, 3.55, C.text2);
    txt(s, "Hệ thống làm gì", { x: M + 0.3, y: CT + 0.22, w: lw - 0.6, h: 0.4, fontSize: 17, bold: true, color: C.accent2 });
    txt(s, "Ghi nhận hàng vào từ nhà cung cấp, hàng ra cho khách và công trình. Lúc nào cũng trả lời được: hàng này là gì, còn bao nhiêu, nằm ở kệ nào, lô nào sắp hết hạn, ai đã nhập theo chứng từ nào, đã giao đúng người chưa.",
      { x: M + 0.3, y: CT + 0.75, w: lw - 0.6, h: 2.7, fontSize: 15, color: C.background1 });
    const items = [
      ["LuPackage", "Danh mục vật tư", "Mã tự sinh, mã vạch, lô"],
      ["LuWarehouse", "Kho và tồn", "Theo kho, lô, vị trí kệ"],
      ["LuClipboardCheck", "Mua, nhận hàng", "Duyệt đơn, kiểm nghiệm"],
      ["LuScanLine", "Bán, soạn hàng", "Quét khi lấy, Saga, hóa đơn"],
      ["LuTruck", "Vận chuyển", "Xe tự giao, hãng, nhãn QR"],
      ["LuChartColumn", "Báo cáo, giám sát", "Báo cáo, Prometheus"],
    ];
    const x0 = M + lw + 0.3, cw = (W - M - x0 - 0.3) / 2, ch = 1.08;
    for (let i = 0; i < 6; i++) {
      const x = x0 + (i % 2) * (cw + 0.3), y = CT + Math.floor(i / 2) * (ch + 0.155);
      card(s, x, y, cw, ch);
      await badge(s, x + 0.2, y + 0.24, 0.6, items[i][0], i === 0 ? "amber" : "teal");
      txt(s, items[i][1], { x: x + 0.95, y: y + 0.14, w: cw - 1.1, h: 0.42, fontSize: 16, bold: true, color: C.text2 });
      txt(s, items[i][2], { x: x + 0.95, y: y + 0.56, w: cw - 1.1, h: 0.42, fontSize: 14 });
    }
    // lộ trình bài
    const y = CT + 3.8, sw = (CW - 0.4) / 5;
    for (let i = 0; i < 5; i++) {
      const x = M + i * (sw + 0.1);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: sw, h: 1.0, rectRadius: 0.1, fill: { color: i === 2 || i === 3 ? "E6F2EE" : C.background2 }, line: { color: HEX.accent5, width: 1 } });
      numBadge(s, x + 0.15, y + 0.25, 0.5, i + 1);
      txt(s, PARTS[i], { x: x + 0.8, y, w: sw - 0.9, h: 1.0, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
    }
  }

  // 3. Vai trò và use case
  {
    const s = slide(0, "Đề tài", "Sáu vai trò dùng chung một hệ thống", "40 use case chia sáu phân hệ. Người đặt, người duyệt, người nhận hàng là ba người khác nhau");
    const f = diagram(s, "01-tong-quan.png", M, CT, 6.3, CB - CT, "Sơ đồ use case tổng quan: tác nhân và phân hệ", false);
    const x2 = M + f.w + 0.4, w2 = W - M - x2;
    const g = diagram(s, "00-tac-nhan.png", x2, CT, w2, 2.45, "Sơ đồ tác nhân, tổng quát hóa", false);
    const y2 = CT + g.h + 0.35;
    card(s, x2, y2, w2, CB - y2, "FBF1E1");
    await badge(s, x2 + 0.25, y2 + 0.25, 0.55, "LuScale", "amber");
    txt(s, [
      { text: "Tách nhiệm vụ. ", options: { bold: true } },
      { text: "MUA_HANG lập đơn nhưng không nhập kho được. THU_KHO nhận hàng nhưng không lập đơn được. Đơn trên 10 triệu phải có QUAN_LY duyệt. KE_TOAN chỉ đọc báo cáo." },
    ], { x: x2 + 1.0, y: y2 + 0.15, w: w2 - 1.2, h: CB - y2 - 0.3, fontSize: 14.5, valign: "middle" });
  }

  // 4. Vấn đề nghiệp vụ
  pres.addSection({ title: "Vấn đề" });
  {
    const s = slide(1, "Vấn đề", "Sáu vấn đề thường gặp ở kho của cửa hàng vật liệu", "Gốc chung: hàng không định danh rõ, không có chứng từ, lúc giao không ai kiểm");
    const P = [
      ["LuTags", "Một mặt hàng, nhiều cách ghi", "“XM PCB40”, “xi măng pcb 40”; “ỐNG 27” và “ONG-27”", "Tồn bị tách thành nhiều dòng, cộng sai"],
      ["LuBarcode", "Quét, gõ nhầm mã vạch", "Đọc nhầm một chữ số: …016 thay vì …015", "Nhập nhầm sang mặt hàng khác"],
      ["LuPackageX", "Hàng giao không khớp đơn", "Đặt 50 bao, giao 50, có 2 bao rách", "Nhập cả 50 thì sổ nhiều hơn hàng dùng được"],
      ["LuCalendarClock", "Hàng có hạn, nằm rải nhiều kệ", "Xi măng, keo để lâu sẽ hỏng; một mã ở ba kệ", "Bao cũ nằm lại, mất công tìm, lấy nhầm lô"],
      ["LuTruck", "Giao nhầm hàng, nhầm người", "Lấy nhầm lô; xếp kiện của đơn khác lên xe", "Khách nhận sai, hàng thất lạc không ai chịu"],
      ["LuUserX", "Một người làm trọn từ đặt tới nhận", "Tự lập đơn, tự khai đã nhận đủ", "Dễ gian lận, không ai đối chiếu"],
    ];
    const cw = (CW - 0.6) / 3, ch = 2.35;
    for (let i = 0; i < 6; i++) {
      const x = M + (i % 3) * (cw + 0.3), y = CT + Math.floor(i / 3) * (ch + 0.25);
      card(s, x, y, cw, ch);
      await badge(s, x + 0.25, y + 0.25, 0.58, P[i][0], "red");
      txt(s, P[i][1], { x: x + 1.0, y: y + 0.2, w: cw - 1.15, h: 0.7, fontSize: 16, bold: true, color: C.text2, valign: "middle" });
      txt(s, P[i][2], { x: x + 0.25, y: y + 1.0, w: cw - 0.5, h: 0.62, fontSize: 13.5, italic: true });
      txt(s, "→ " + P[i][3], { x: x + 0.25, y: y + 1.62, w: cw - 0.5, h: 0.65, fontSize: 13.5, bold: true, color: C.accent3 });
    }
  }

  // 5. Vấn đề kỹ thuật
  {
    const s = slide(1, "Vấn đề", "Chia thành nhiều dịch vụ thì sinh thêm năm khó khăn", "Đây là cái giá của SOA: mỗi dịch vụ tự chủ, nhưng dữ liệu và giao dịch bị chia ra");
    const R = [
      ["LuUnlink", "Dữ liệu nằm ở nhiều DB", "Mã ở catalog, tồn ở inventory, đơn ở purchasing, sales. Không có khóa ngoại nối các DB."],
      ["LuWorkflow", "Một nghiệp vụ đi qua nhiều dịch vụ", "Nhận hàng, giao hàng chạm ba, bốn dịch vụ. Không gói được trong một transaction."],
      ["LuWifiOff", "Mạng chậm, dịch vụ không trả lời", "Bên gọi không biết kho đã ghi hay chưa. Gửi lại có thể nhập, xuất hai lần."],
      ["LuShieldAlert", "Có thể gọi thẳng cổng dịch vụ", "Bỏ qua gateway là bỏ qua bước kiểm quyền, nếu dịch vụ không tự kiểm lại."],
      ["LuActivity", "Không biết dịch vụ nào chậm, dịch vụ nào chết", "Tám tiến trình chạy riêng. Một dịch vụ chậm thì cả quy trình chậm theo, nhìn giao diện không biết chỗ nào."],
    ];
    const lw = 8.3, rh = 0.88;
    for (let i = 0; i < 5; i++) {
      const y = CT + i * (rh + 0.13);
      card(s, M, y, lw, rh);
      await badge(s, M + 0.2, y + 0.16, 0.56, R[i][0], i === 2 || i === 4 ? "amber" : "teal");
      txt(s, R[i][1], { x: M + 1.0, y: y + 0.06, w: lw - 1.2, h: 0.36, fontSize: 15, bold: true, color: C.text2 });
      txt(s, R[i][2], { x: M + 1.0, y: y + 0.42, w: lw - 1.2, h: 0.44, fontSize: 13 });
    }
    const x2 = M + lw + 0.35, w2 = W - M - x2;
    card(s, x2, CT, w2, CB - CT, C.text2);
    const stats = [["8", "dịch vụ"], ["6", "cơ sở dữ liệu riêng"], ["1", "cửa vào: gateway :9100"]];
    for (let i = 0; i < 3; i++) {
      const y = CT + 0.3 + i * 1.5;
      txt(s, stats[i][0], { x: x2 + 0.3, y, w: 1.3, h: 1.1, fontSize: 54, bold: true, color: C.accent2, valign: "middle" });
      txt(s, stats[i][1], { x: x2 + 1.6, y, w: w2 - 1.8, h: 1.1, fontSize: 16, color: C.background1, valign: "middle" });
    }
  }

  // 6. Hướng giải quyết tổng quát
  pres.addSection({ title: "Cách giải quyết" });
  {
    const s = slide(2, "Cách giải quyết", "Mỗi vấn đề có một cách giải và một chỗ trong code", "Định danh hàng rõ ràng, quy trình có chứng từ, dịch vụ tự bảo vệ dữ liệu của mình");
    const rows = [
      ["Vấn đề", "Cách giải quyết", "Công cụ, code"],
      ["Nhiều cách ghi một mặt hàng", "Máy cấp mã theo nhóm; so tên + ĐVT bỏ dấu, không cấp mã thứ hai", "next_item_code, name_key, /items/resolve"],
      ["Quét, gõ nhầm mã vạch", "Mã vạch GTIN kiểm chữ số Mod 10, tra khớp tuyệt đối", "normalize_gtin, GET /items/lookup"],
      ["Hàng giao không khớp, hàng hỏng", "Kiểm nghiệm tách đạt, không đạt; chỉ phần đạt vào kho", "receive_order, biên bản KN, phiếu PN"],
      ["Hạn dùng, vị trí kệ", "Ghi lô, hạn, kệ khi nhập; xuất hạn gần trước (FEFO)", "stock_lots, _allocate_fefo"],
      ["Giao nhầm hàng, kiện, người", "Soạn có quét; nhãn kiện QR quét lên xe; mã nhận hàng; hoàn kho đúng lô", "pick/scan, shipments/scan, delivery_code"],
      ["Gửi lại khi mạng lỗi", "Mỗi lệnh ghi một khóa; khóa đã ghi thì trả kết quả cũ", "Idempotency-Key, idem_key UNIQUE"],
      ["Nghiệp vụ đi qua nhiều dịch vụ", "Một dịch vụ điều phối; lỗi giữa chừng thì bù trừ", "purchasing, sales: Saga"],
      ["Gian lận, gọi vòng qua gateway", "Sáu vai trò; một bảng quyền, kiểm ở cả hai lớp", "JWT, POLICY, install_guard"],
      ["Không biết dịch vụ nào chậm, chết", "Mỗi dịch vụ tự đo; Prometheus kéo số liệu về một chỗ", "/metrics, Prometheus"],
    ];
    tbl(s, rows, { x: M, y: CT - 0.05, w: CW, colW: [3.2, 5.2, CW - 8.4], fontSize: 13, rowH: 0.49, mono: [2] });
  }

  // 7. Bốn lớp định danh
  {
    const s = slide(2, "Cách giải quyết", "Định danh hàng hóa bằng bốn lớp", "Từ mặt hàng tới từng nhóm bao trên kệ. Ví dụ lấy từ lần chạy thật ngày 02/12/2026");
    const layers = [
      ["LuTag", "1. Mã vật tư", "XM-PCB40 · XM-0001", "Mỗi biến thể một mã. Hàng mới thì máy tự cấp theo nhóm, người không phải đặt mã. Chữ hoa, không dấu. Không đổi, không dùng lại."],
      ["LuBarcode", "2. Mã vạch GTIN", "2000000000015 → OC-M6", "In trên bao bì, quét ra đúng một vật tư. Chữ số cuối kiểm tra Mod 10. Hàng Việt Nam có đầu 893; dữ liệu demo dùng dải 20–29 nội bộ."],
      ["LuCalendarClock", "3. Lô, hạn, nguồn hàng", "L2612 · 2027-04-30", "Bao này thuộc đợt giao nào, của nhà cung cấp nào, nhập ngày nào, còn hạn không. Khách được chỉ định nguồn khi mua."],
      ["LuMapPin", "4. Vị trí kệ", "B-02-01", "Dãy B, kệ 02, ô 01. Lệnh xuất trả về kệ để thủ kho đi lấy."],
    ];
    const lw = 8.2, lh = 1.1;
    for (let i = 0; i < 4; i++) {
      const y = CT + i * (lh + 0.13);
      card(s, M, y, lw, lh);
      await badge(s, M + 0.2, y + 0.24, 0.62, layers[i][0], i === 2 ? "amber" : "teal");
      txt(s, layers[i][1], { x: M + 1.0, y: y + 0.1, w: 3.1, h: 0.42, fontSize: 16, bold: true, color: C.text2 });
      txt(s, layers[i][2], { x: M + 1.0, y: y + 0.56, w: 3.1, h: 0.4, fontSize: 13.5, fontFace: "Courier New", color: C.accent1, bold: true });
      txt(s, layers[i][3], { x: M + 4.15, y: y + 0.08, w: lw - 4.3, h: lh - 0.16, fontSize: 13, valign: "middle" });
    }
    const x2 = M + lw + 0.35, w2 = W - M - x2;
    card(s, x2, CT, w2, CB - CT, C.text2);
    txt(s, "Các loại số do máy cấp", { x: x2 + 0.3, y: CT + 0.2, w: w2 - 0.6, h: 0.45, fontSize: 17, bold: true, color: C.accent2 });
    txt(s, [
      { text: "Khóa nội bộ id", options: { bold: true, breakLine: true } },
      { text: "Số tự tăng, chỉ máy dùng. Dịch vụ khác lưu item_id, không chép mã chữ.", options: { breakLine: true } },
      { text: " ", options: { breakLine: true, fontSize: 6 } },
      { text: "Mã vật tư mới", options: { bold: true, breakLine: true } },
      { text: "XM-0001, KEO-0001: tiền tố theo nhóm, số theo bộ đếm từng nhóm.", options: { breakLine: true } },
      { text: " ", options: { breakLine: true, fontSize: 6 } },
      { text: "Số chứng từ", options: { bold: true, breakLine: true } },
      { text: "PO, KN, PN, SH, PX, HD, HK-<năm>-<số>. Cấp liên tục theo năm, in lên giấy để đối chiếu." },
    ], { x: x2 + 0.3, y: CT + 0.75, w: w2 - 0.6, h: CB - CT - 0.9, fontSize: 13.5, color: C.background1 });
  }

  // 8. Hành trình đơn mua → hàng có mã
  {
    const s = slide(2, "Cách giải quyết", "Mỗi dòng đơn mua trỏ tới một mã; hàng mới thì máy sinh mã", "PO-2026-00001 (hàng có sẵn) và PO-2026-00003 (hàng mới), chạy thật qua gateway ngày 02/12/2026");
    const f = diagram(s, "19-hanh-trinh-ma-hang.png", M, CT, 5.7, CB - CT, "Từ đơn mua tới hàng có mã trên kệ", false);
    const x2 = M + f.w + 0.35, w2 = W - M - x2;
    const rows = [
      ["Bước", "Sinh ra", "Ai cấp"],
      ["① Hàng có sẵn", "dòng PO-2026-00001 trỏ XM-PCB40, id = 1", "MUA_HANG chọn"],
      ["② Hàng mới", "'Xi măng PCB30 bao 50 kg' → XM-0002", "catalog cấp mã"],
      ["② Gõ lại, khác dấu", "'keo dan gach C1 bao 25kg' → KEO-0001 có sẵn", "catalog so name_key"],
      ["③ Kiểm nghiệm", "KN-2026-00001, PN-2026-00001", "purchasing tự cấp số"],
      ["③ Gắn lô, kệ", "L2612, hạn 2027-04-30, B-02-01", "lô theo bao bì, kệ thủ kho chọn"],
      ["④ Ghi tồn", "(KHO-01, XM-PCB40, L2612, B-02-01, NCC-01, ngày nhập) = 48", "inventory"],
    ];
    tbl(s, rows, { x: x2, y: CT - 0.05, w: w2, colW: [1.7, 3.15, w2 - 4.85], fontSize: 11.5, rowH: 0.5 });
    const y = CT + 7 * 0.5 + 0.2;
    card(s, x2, y, w2, CB - y, "FBF1E1");
    txt(s, [
      { text: "Mã của một nhóm hàng trên kệ ", options: { bold: true } },
      { text: "là bộ khóa trong stock_lots: kho, mã, lô, kệ, nhà cung cấp, ngày nhập. 2 bao rách không vào tồn; đơn chờ giao bù." },
    ], { x: x2 + 0.25, y: y + 0.1, w: w2 - 0.5, h: CB - y - 0.2, fontSize: 13.5, valign: "middle" });
  }

  // 9. Quy trình nhập kho chuẩn
  {
    const s = slide(2, "Cách giải quyết", "Nhập kho theo quy trình chuẩn mười bước", "Theo chứng từ của Thông tư 99/2025/TT-BTC. Cột cuối: hệ thống làm tới đâu");
    const rows = [
      ["Bước", "Người làm", "Dịch vụ", "Hệ thống"],
      ["1. Lập đơn mua PO-…", "MUA_HANG", "purchasing", "Có"],
      ["2. Xác nhận, duyệt nếu vượt hạn mức", "MUA_HANG, QUAN_LY", "purchasing", "Có"],
      ["3. Chuẩn bị nhận, chỗ trên kệ", "THU_KHO", "—", "Một phần"],
      ["4. Đối chiếu phiếu giao, hóa đơn với đơn", "THU_KHO", "—", "Một phần"],
      ["5. Quét mã, xác định đúng vật tư", "THU_KHO", "catalog", "Có"],
      ["6. Kiểm nghiệm: đạt, không đạt, lô, hạn", "THU_KHO", "purchasing", "Có · KN 03-VT"],
      ["7. Nhập kho phần đạt", "Hệ thống", "inventory", "Có · PN 01-VT"],
      ["8. Cất hàng lên kệ đã ghi", "THU_KHO", "inventory", "Một phần"],
      ["9. Trả hàng không đạt, chờ giao bù", "THU_KHO, MUA_HANG", "purchasing", "Một phần"],
      ["10. Ký chứng từ, chuyển kế toán", "THU_KHO, KE_TOAN", "in chứng từ", "Một phần"],
    ];
    tbl(s, rows, { x: M, y: CT - 0.05, w: 7.9, colW: [3.75, 1.9, 1.15, 1.1], fontSize: 12, rowH: 0.44 });
    diagram(s, "16-quy-trinh-nhap-kho.png", M + 8.2, CT - 0.05, W - 2 * M - 8.2, CB - CT + 0.05, "Lưu đồ quy trình nhập kho chuẩn");
  }

  // 10. Nhận hàng giữa các dịch vụ
  {
    const s = slide(2, "Cách giải quyết", "Kiểm hết trước khi ghi, lưu phiếu chờ trước khi gọi kho", "Một lần nhận hàng nhìn từ phía các dịch vụ");
    const f = diagram(s, "14-nhan-hang.png", M, CT, 6.6, CB - CT, "Sơ đồ tuần tự nhận hàng có kiểm nghiệm", false);
    const x2 = M + f.w + 0.4;
    await iconRows(s, [
      ["LuListChecks", "Số đạt ≤ số còn lại. Có hàng hỏng thì phải ghi lý do"],
      ["LuCalendarX", "Hàng theo dõi lô phải có lô, hạn. Lô đã hết hạn thì ghi là không đạt", "amber"],
      ["LuFileText", "Biên bản KN và số phiếu PN được lưu trước khi gọi kho"],
      ["LuKeyRound", "Phiếu PENDING kèm khóa. Kho không trả lời: thử lại một lần, rồi 503, lần sau gửi lại đúng khóa"],
      ["LuCircleCheck", "Mọi dòng đủ số đạt thì đơn chuyển RECEIVED"],
    ], x2, CT + 0.05, W - M - x2, 0.98, 14);
  }

  // 11. Chứng từ
  {
    const s = slide(2, "Cách giải quyết", "Mỗi lần nhận hàng để lại hai chứng từ in được", "Lần chạy ngày 02/12/2026: 50 bao xi măng giao tới, 48 đạt, 2 bao rách");
    const cw = (CW - 0.35) / 2;
    const f1 = diagram(s, "chung-tu-bien-ban.png", M, CT + 0.1, cw, 4.0, "Biên bản kiểm nghiệm KN-2026-00001");
    const f2 = diagram(s, "chung-tu-phieu-nhap.png", M + cw + 0.35, CT + 0.1, cw, 4.0, "Phiếu nhập kho PN-2026-00001");
    const y = CT + 0.1 + Math.max(f1.h, f2.h) + 0.3;
    txt(s, "Biên bản kiểm nghiệm KN-2026-00001 · mẫu 03-VT: số thực giao, đạt, không đạt, lý do", { x: M, y, w: cw, h: 0.7, fontSize: 14, bold: true, color: C.text2, align: "center" });
    txt(s, "Phiếu nhập kho PN-2026-00001 · mẫu 01-VT: chỉ 48 bao đạt, kèm lô và kệ", { x: M + cw + 0.35, y, w: cw, h: 0.7, fontSize: 14, bold: true, color: C.text2, align: "center" });
  }

  // 12. Trạng thái đơn mua
  {
    const s = slide(2, "Cách giải quyết", "Đơn mua chỉ đổi trạng thái theo luật đã định", "Sáu trạng thái. Nhận một phần vẫn ORDERED, đủ số đạt mới RECEIVED");
    const f = diagram(s, "15-trang-thai-don-mua.png", M, CT, 6.6, CB - CT, "Sơ đồ trạng thái đơn mua", false);
    const x2 = M + f.w + 0.5, w2 = W - M - x2;
    const rules = [
      ["LuStamp", "Tổng trên 10 triệu: chờ QUAN_LY duyệt hoặc từ chối"],
      ["LuPackageCheck", "Mỗi lần nhận có một biên bản. Hàng không đạt trả lại, dòng đơn vẫn mở. PO-2026-00001 đang ở 48/50"],
      ["LuBan", "Hủy chỉ khi chưa nhận gì và không còn phiếu chờ đối soát với kho", "red"],
    ];
    for (let i = 0; i < 3; i++) {
      const y = CT + i * 1.6;
      card(s, x2, y, w2, 1.4);
      await badge(s, x2 + 0.25, y + 0.38, 0.6, rules[i][0], rules[i][2] || "teal");
      txt(s, rules[i][1], { x: x2 + 1.05, y, w: w2 - 1.25, h: 1.4, fontSize: 15, valign: "middle" });
    }
  }

  // 13. Quy trình xuất kho, giao hàng chuẩn
  {
    const s = slide(2, "Cách giải quyết", "Xuất kho, giao hàng theo quy trình chuẩn tám bước", "Chứng từ PX theo mẫu 02-VT của Thông tư 99/2025/TT-BTC. Cột cuối: hệ thống làm tới đâu");
    const rows = [
      ["Bước", "Người làm", "Dịch vụ", "Hệ thống"],
      ["1. Lập đơn bán SO-…, in đơn cho khách ký", "BAN_HANG", "sales", "Có · đơn đặt hàng"],
      ["2. Gửi đơn; duyệt đề nghị xuất nội bộ", "BAN_HANG, QUAN_LY", "sales", "Một phần"],
      ["3. Lập phiếu soạn SH-, chọn lô, kệ theo FEFO", "THU_KHO", "sales, inventory", "Có"],
      ["4. Soạn hàng có quét mã, lô, số lượng", "THU_KHO", "sales", "Có"],
      ["5. Xuất kho theo Saga, cấp mã nhận hàng", "THU_KHO", "sales, inventory", "Có · PX 02-VT, HD"],
      ["6. Dán nhãn QR, in phiếu xe, quét đủ kiện", "THU_KHO, tài xế", "shipping", "Có · phiếu cho xe"],
      ["7. Giao: khách đọc mã 6 số, ký phiếu xuất", "Tài xế, người nhận", "shipping, sales", "Có"],
      ["8. Giao hỏng: hoàn về kho đúng lô cũ", "THU_KHO", "shipping, sales", "Có · HK"],
    ];
    tbl(s, rows, { x: M, y: CT - 0.05, w: 8.4, colW: [3.7, 1.85, 1.35, 1.5], fontSize: 12, rowH: 0.44 });
    const y = CT - 0.05 + 9 * 0.44 + 0.3;
    card(s, M, y, 8.4, CB - y, "FBF1E1");
    txt(s, [
      { text: "Bước 2 mới làm một phần: ", options: { bold: true } },
      { text: "đơn bán gửi đi là kho soạn được; phiếu đề nghị xuất có duyệt cho công trình nội bộ chưa có." },
    ], { x: M + 0.2, y: y + 0.05, w: 8.0, h: CB - y - 0.1, fontSize: 13, valign: "middle" });
    diagram(s, "24-quy-trinh-giao-hang.png", M + 8.7, CT - 0.05, W - 2 * M - 8.7, CB - CT + 0.05, "Lưu đồ quy trình xuất kho, giao hàng chuẩn");
  }

  // 13. FEFO
  {
    const s = slide(2, "Cách giải quyết", "Xuất kho lấy lô hết hạn trước (FEFO)", "Lô hết hạn bị loại. Khóa ghi để không xuất quá tồn. Gửi lại cùng khóa không trừ hai lần");
    const f = diagram(s, "17-xuat-kho-fefo.png", M, CT, 3.0, CB - CT, "Lưu đồ xuất kho FEFO", false);
    const x2 = M + f.w + 0.45, w2 = W - M - x2;
    txt(s, "Chạy thật: xuất 50 bao xi măng, tồn 60 bao ở hai lô", { x: x2, y: CT, w: w2, h: 0.4, fontSize: 16, bold: true, color: C.accent1 });
    const rows = [
      ["Lô", "Hạn dùng", "Kệ", "Tồn", "Lấy"],
      ["DK-2026 (tồn đầu kỳ)", "2027-01-31", "A-01-01", "12", "12"],
      ["L2612 (PN-2026-00001)", "2027-04-30", "B-02-01", "48", "38"],
    ];
    tbl(s, rows, { x: x2, y: CT + 0.5, w: w2, colW: [w2 - 4.5, 1.45, 1.15, 0.9, 1.0], fontSize: 14, rowH: 0.45 });
    await iconRows(s, [
      ["LuLock", "BEGIN IMMEDIATE khóa ghi trước khi đọc tồn: hai lệnh xuất cùng lúc không cùng vượt tồn"],
      ["LuKeyRound", "Gửi lại đúng khóa DEMO-FEFO-1: kho trả chứng từ cũ (replayed: true), tồn vẫn còn 10"],
      ["LuCalendarX", "Lô hết hạn không được xuất; thiếu tồn còn hạn thì 409, báo rõ số đã hết hạn", "amber"],
    ], x2, CT + 2.05, w2, 1.0, 14);
  }

  // 14. Saga
  {
    const s = slide(2, "Cách giải quyết", "Giao đơn nhiều dòng theo Saga: lỗi giữa chừng thì bù trừ", "Một nghiệp vụ đi qua hai dịch vụ nên không dùng được một transaction");
    const f = diagram(s, "18-saga-giao-hang.png", M, CT, 6.6, CB - CT, "Sơ đồ tuần tự Saga giao hàng", false);
    const x2 = M + f.w + 0.45;
    await iconRows(s, [
      ["LuTruck", "Xuất từng vị trí đã soạn, mỗi vị trí một khóa SO-…-<lượt>-L<dòng>-P<vị trí>"],
      ["LuSearch", "Kho không trả lời thì tra theo khóa để biết chắc đã ghi chưa, không đoán"],
      ["LuUndo2", "Lệnh k lỗi: nhập lại đúng lô các lệnh đã xuất, chứng từ đuôi -BU, trả 409", "amber"],
      ["LuTriangleAlert", "Bù cũng lỗi: đánh dấu cần đối soát tay, trả 500, không im lặng", "red"],
    ], x2, CT + 0.15, W - M - x2, 1.15, 14.5);
  }

  // 15. Bốn chốt chống giao nhầm
  {
    const s = slide(2, "Cách giải quyết", "Giao hàng qua bốn chốt kiểm để không giao nhầm", "Mỗi chốt đã thử cố tình làm sai trên bộ dữ liệu tạm ngày 02/12/2026; dòng chữ đỏ là câu hệ thống trả về");
    const G = [
      ["LuScanLine", "① Soạn hàng có quét", "Kho lập phiếu soạn SH-, chọn lô, kệ theo FEFO. Người soạn quét mã, gõ số lô, số lượng. Chưa quét đủ thì không xuất kho.",
        "Sai lô: quét lô DK-2026, nhưng XM-PCB40 phải lấy lô L2612 ở kệ B-02-01 còn 4"],
      ["LuPackageCheck", "② Xuất đúng lô đã quét", "Saga xuất từng vị trí đã soạn. Lô bị lấy mất giữa chừng thì hoàn tác, không lấy lô khác thay vào.",
        "Giao hàng thất bại, đã hoàn tác 1 lệnh xuất: Không đủ tồn kho: hiện có 2, yêu cầu 5; … bấm Soạn lại"],
      ["LuQrCode", "③ Nhãn kiện QR, quét lên xe", "Mỗi kiện một nhãn <vận đơn>-K<i>. Thiếu kiện thì xe không xuất phát, hãng không nhận.",
        "KHÔNG XẾP: kiện TG202600001-K1 thuộc vận đơn TG202600001 (đơn SO-2026-00001), không phải SIM… (đơn SO-2026-00002)"],
      ["LuKeyRound", "④ Mã nhận hàng 6 số", "Chỉ BAN_HANG xem, in trên hóa đơn khi bán hàng in. Khách đọc đúng mã mới báo đã giao; sai 5 lần thì khóa.",
        "Sai mã nhận hàng: không giao. Hỏi lại khách mã 6 số in trên hóa đơn hoặc tin nhắn"],
    ];
    const gw = (CW - 3 * 0.25) / 4, gh = 3.75;
    for (let i = 0; i < 4; i++) {
      const x = M + i * (gw + 0.25);
      card(s, x, CT, gw, gh);
      await badge(s, x + 0.2, CT + 0.2, 0.6, G[i][0], i === 3 ? "amber" : "teal");
      txt(s, G[i][1], { x: x + 0.9, y: CT + 0.15, w: gw - 1.0, h: 0.7, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
      txt(s, G[i][2], { x: x + 0.2, y: CT + 0.95, w: gw - 0.4, h: 1.45, fontSize: 12.5 });
      s.addShape(pres.shapes.RECTANGLE, { x: x + 0.2, y: CT + 2.45, w: gw - 0.4, h: 1.15, fill: { color: "FBEDEA" }, line: { type: "none" } });
      txt(s, G[i][3], { x: x + 0.3, y: CT + 2.5, w: gw - 0.6, h: 1.05, fontSize: 11, italic: true, color: C.accent3, valign: "middle" });
      if (i < 3) s.addText("›", { x: x + gw - 0.02, y: CT + 0.2, w: 0.3, h: 0.6, fontSize: 26, bold: true, color: C.accent1, align: "center", valign: "middle", margin: 0, isTextBox: true });
    }
    const y = CT + gh + 0.2;
    card(s, M, y, CW, CB - y, C.text2);
    await badge(s, M + 0.2, y + 0.15, 0.55, "LuUndo2", "amber");
    txt(s, [
      { text: "Giao không thành công → Hoàn về kho. ", options: { bold: true, color: C.accent2 } },
      { text: "shipping báo sales bằng token dịch vụ; sales nhập lại đúng lô, kệ, NCC, ngày nhập. Chạy thật: OC-M6 120 → 130, phiếu HK-2026-00001, đơn không tính doanh thu." },
    ], { x: M + 0.95, y: y + 0.05, w: CW - 1.15, h: CB - y - 0.1, fontSize: 13.5, color: C.background1, valign: "middle" });
  }

  // 16. Chứng từ bán hàng: sáu tờ theo thứ tự xảy ra, từ lúc khách đặt tới lúc xe đi
  {
    const s = slide(2, "Cách giải quyết", "Một đơn bán in được sáu chứng từ, từ lúc đặt tới lúc lên xe", "In từ đơn chạy thật trên bộ dữ liệu tạm: SO-2026-00004 ngày 02/12/2026 (tờ 2, 3, 5), SO-2026-00003 ngày 08/12/2026 (tờ 1, 4, 6)");
    const D = [
      ["chung-tu-don-dat-hang.png", "Đơn đặt hàng SO-: tạm tính gồm thuế, khách ký", "Đơn đặt hàng SO-2026-00003, thuế suất 8% và 10%"],
      ["chung-tu-phieu-soan.png", "Phiếu soạn SH-: xếp theo kệ, lô phải lấy", "Phiếu soạn hàng SH-2026-00004"],
      ["chung-tu-phieu-giao.png", "Phiếu xuất kho PX- (02-VT): lô, kệ thực lấy", "Phiếu xuất kho kiêm giao hàng PX-2026-00004"],
      ["chung-tu-hoa-don.png", "Hóa đơn HD-: thuế 8% và 10%, mã nhận hàng", "Hóa đơn HD-2026-00003 có thuế GTGT và mã nhận hàng"],
      ["nhan-kien.png", "Nhãn kiện QR: quét khi xếp lên xe", "Nhãn kiện TG202600003-K1 có mã QR"],
      ["chung-tu-phieu-xe.png", "Phiếu giao cho xe VD-: kiện, hàng, thu hộ, ô ký", "Phiếu giao hàng cho xe VD-2026-00003"],
    ];
    const gap = 0.3, cw = (CW - 2 * gap) / 3, rh = (CB - CT - 0.15) / 2, ih = rh - 0.5;
    for (let i = 0; i < 6; i++) {
      const x = M + (i % 3) * (cw + gap), y = CT + Math.floor(i / 3) * (rh + 0.15);
      card(s, x, y, cw, rh);
      diagram(s, D[i][0], x + 0.1, y + 0.08, cw - 0.2, ih, D[i][2]);
      s.addShape(pres.shapes.OVAL, { x: x + 0.1, y: y + ih + 0.14, w: 0.3, h: 0.3, fill: { color: i === 0 || i === 5 ? C.accent2 : C.accent1 }, line: { type: "none" } });
      s.addText(String(i + 1), { x: x + 0.1, y: y + ih + 0.14, w: 0.3, h: 0.3, fontSize: 11, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
      txt(s, D[i][1], { x: x + 0.48, y: y + ih + 0.1, w: cw - 0.55, h: 0.38, fontSize: 11.5, bold: true, color: C.text2, valign: "middle" });
    }
  }

  // 15. Phân quyền
  {
    const s = slide(2, "Cách giải quyết", "Một bảng quyền, kiểm ở cả gateway và dịch vụ", "JWT mang vai trò. Gọi thẳng cổng dịch vụ vẫn bị chặn");
    const f = diagram(s, "13-dang-nhap.png", M, CT, 6.4, CB - CT, "Sơ đồ tuần tự đăng nhập và phân quyền", false);
    const x2 = M + f.w + 0.45, w2 = W - M - x2;
    s.addShape(pres.shapes.RECTANGLE, { x: x2, y: CT, w: w2, h: 2.45, fill: { color: "1E2A28" }, line: { type: "none" } });
    txt(s, 'POLICY["inventory"] = [\n  ("POST", "/movements/receive", {THU_KHO})]\nPOLICY["purchasing"] = [\n  ("POST", "/orders/{id}/approve", {QUAN_LY})]\nPOLICY["sales"] = [\n  ("POST", "/orders/{id}/pick/scan", {THU_KHO}),\n  ("GET",  "/orders/{id}/delivery-code", {BAN_HANG})]', { x: x2 + 0.2, y: CT + 0.15, w: w2 - 0.4, h: 2.2, fontSize: 11, fontFace: "Courier New", color: "D7E9E3" });
    await iconRows(s, [
      ["LuKeyRound", "Mật khẩu băm PBKDF2-SHA256. JWT HS256 có sub, role, exp"],
      ["LuShieldCheck", "ADMIN là vai trò tổng, không ghi trong bảng, luôn qua"],
      ["LuBan", "Chạy thật: MUA_HANG gọi nhập kho → 403; THU_KHO xem mã nhận hàng → 403. Thiếu token → 401", "red"],
    ], x2, CT + 2.75, w2, 0.98, 14);
  }

  // 16. SOA 9 lớp
  pres.addSection({ title: "Công cụ và code" });
  {
    const s = slide(3, "Công cụ và code", "Kiến trúc dựng theo khung SOA chín lớp", "Theo The Open Group: 5 lớp chức năng và 4 lớp hỗ trợ cắt ngang, áp vào đồ án");
    const rows = [
      ["Lớp", "Trong đồ án"],
      ["Bên dùng dịch vụ", "Giao diện web, Python client, trang in, trang tra cứu vận đơn"],
      ["Quy trình nghiệp vụ", "Nhận hàng có kiểm nghiệm · soạn, giao (Saga), hoàn kho · báo cáo"],
      ["Dịch vụ", "8 dịch vụ REST, hợp đồng OpenAPI ở /docs"],
      ["Thành phần dịch vụ", "Mã FastAPI từng dịch vụ, thư viện common/"],
      ["Hệ thống vận hành", "SQLite riêng mỗi dịch vụ, uvicorn, Docker Compose"],
      ["Tích hợp", "API Gateway một cửa vào. Không dùng ESB"],
      ["Chất lượng dịch vụ", "JWT, POLICY, Idempotency-Key, token dịch vụ, Prometheus"],
      ["Thông tin", "Mỗi dịch vụ sở hữu dữ liệu; quy tắc mã, số chứng từ dùng chung"],
      ["Quản trị", "Danh bạ /api/services, phiên bản, bảng quyền một nơi"],
    ];
    tbl(s, rows, { x: M + 4.4, y: CT - 0.05, w: CW - 4.4, colW: [2.7, CW - 4.4 - 2.7], fontSize: 13.5, rowH: 0.49 });
    const bx = M, by = CT, bw = 4.0, bh = CB - CT;
    const horiz = ["Bên dùng dịch vụ", "Quy trình nghiệp vụ", "Dịch vụ", "Thành phần dịch vụ", "Hệ thống vận hành"];
    const lh = (bh - 0.2) / 5;
    for (let i = 0; i < 5; i++) {
      const y = by + i * lh;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: bx, y, w: 2.55, h: lh - 0.1, rectRadius: 0.08, fill: { color: i === 1 ? C.accent2 : C.accent1 }, line: { type: "none" } });
      txt(s, horiz[i], { x: bx + 0.1, y, w: 2.35, h: lh - 0.1, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
    }
    const side = ["Tích hợp", "Chất lượng DV", "Thông tin", "Quản trị"];
    const sw = (bw - 2.65) / 2;
    for (let i = 0; i < 4; i++) {
      const x = bx + 2.65 + (i % 2) * sw, y = by + Math.floor(i / 2) * (bh / 2);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: sw - 0.08, h: bh / 2 - 0.12, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: HEX.accent5, width: 1 } });
      s.addText(side[i], { x, y, w: sw - 0.08, h: bh / 2 - 0.12, fontSize: 12.5, bold: true, color: C.text2, align: "center", valign: "middle", vert: "vert270", margin: 0, isTextBox: true });
    }
  }

  // 17. Kiến trúc dịch vụ
  {
    const s = slide(3, "Công cụ và code", "Tám dịch vụ, mỗi dịch vụ giữ dữ liệu riêng", "Dịch vụ tác vụ điều phối quy trình, gọi xuống dịch vụ thực thể. Chiều ngược duy nhất: shipping báo về sales");
    const f = diagram(s, "10-kien-truc.png", M, CT, 7.6, CB - CT, "Sơ đồ kiến trúc 8 dịch vụ", false);
    const x2 = M + f.w + 0.4, w2 = W - M - x2;
    await iconRows(s, [
      ["LuDoorOpen", "Gateway :9100 kiểm JWT, quyền, rồi chuyển tiếp kèm token và khóa idempotent"],
      ["LuBox", "Thực thể: catalog giữ mã, inventory giữ tồn, shipping giữ vận đơn. Tiện ích: auth"],
      ["LuDatabase", "Sáu DB SQLite riêng, không đọc chéo"],
    ], x2, CT + 0.05, w2, 0.92, 14);
    const y = CT + 2.95;
    card(s, x2, y, w2, CB - y);
    await badge(s, x2 + 0.22, y + 0.22, 0.52, "LuWorkflow", "teal");
    txt(s, "Điều phối (orchestration)", { x: x2 + 0.9, y: y + 0.2, w: w2 - 1.05, h: 0.55, fontSize: 15.5, bold: true, color: C.text2, valign: "middle" });
    txt(s, "purchasing điều phối nhận hàng, sales điều phối soạn, giao, hoàn kho. shipping báo ngược về sales bằng token dịch vụ 2 phút khi giao xong hoặc hoàn hàng.", { x: x2 + 0.25, y: y + 0.85, w: w2 - 0.5, h: CB - y - 0.95, fontSize: 14 });
  }

  // 18. ERD: mã nằm ở đâu
  {
    const s = slide(3, "Công cụ và code", "Mỗi loại mã nằm ở một bảng, có ràng buộc riêng", "Nét đứt trong sơ đồ là tham chiếu giữa hai DB, kiểm bằng lời gọi API chứ không bằng khóa ngoại");
    const f = diagram(s, "11-erd.png", M, CT - 0.05, 3.0, CB - CT + 0.1, "ERD các bảng mã hàng và nhập kho", false);
    const x2 = M + f.w + 0.4, w2 = W - M - x2;
    const rows = [
      ["Mã", "Bảng, cột", "Ràng buộc"],
      ["Mã vật tư", "catalog · items.code, code_sequences", "UNIQUE, không đổi; số theo nhóm"],
      ["Khóa tên", "catalog · items.name_key", "so trước khi cấp mã mới"],
      ["Mã vạch", "catalog · items.barcode", "UNIQUE khi có, kiểm Mod 10"],
      ["Số đơn, KN, PN", "purchasing · purchase_orders.code, inspections.code", "UNIQUE, cấp theo năm"],
      ["Lô, hạn, kệ, nguồn", "inventory · stock_lots", "khóa (kho, vật tư, lô, kệ, NCC, ngày nhập)"],
      ["SH, PX, HD, HK", "sales · sales_orders.pick_no, delivery_no, invoice_no, return_no", "cấp theo năm"],
      ["Vận đơn, nhãn kiện", "shipping · shipments.tracking_no, shipment_packages.label", "UNIQUE"],
      ["Mã nhận hàng", "sales · sales_orders.delivery_code", "không trả qua API đơn bán"],
      ["Khóa chống trùng", "movements.idem_key, receipts.idem_key", "UNIQUE"],
    ];
    tbl(s, rows, { x: x2, y: CT - 0.05, w: w2, colW: [1.9, 4.35, w2 - 6.25], fontSize: 11.5, rowH: 0.49, mono: [1] });
  }

  // 19. Code quy tắc mã
  {
    const s = slide(3, "Công cụ và code", "Quy tắc mã và cách cấp mã viết một lần trong common/codes.py", "Mọi dịch vụ dùng chung; sai định dạng trả 422, trùng trả 409. Cột phải là kết quả chạy thật ngày 02/12/2026");
    const cw = 6.55;
    s.addShape(pres.shapes.RECTANGLE, { x: M, y: CT, w: cw, h: CB - CT, fill: { color: "1E2A28" }, line: { type: "none" } });
    txt(s, [
      "def name_key(name, unit):     # khóa so trùng",
      "    # 'Xi măng PCB50'|'bao' và 'xi mang  pcb50'|'Bao'",
      "    return plain_text(name).replace(' ', '') + '|' + ...",
      "",
      "PREFIX_RULES = [('xi mang', 'XM'), ('keo', 'KEO'), ...]",
      "def code_prefix(name, category): ...   # mặc định 'VT'",
      "",
      "def next_item_code(conn, prefix):  # XM-0001, XM-0002",
      "    # chạy sau BEGIN IMMEDIATE: hai người không lấy trùng số",
      "    UPDATE code_sequences SET last = last + 1 ...",
      "",
      'CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._-]*$")',
      "def normalize_code(raw):      # mã gõ tay → chữ hoa",
      "",
      "def gtin_check_digit(body):   # GS1 Mod 10",
      "    total = sum(int(d) * (3 if i % 2 == 0 else 1)",
      "                for i, d in enumerate(reversed(body)))",
      "    return (10 - total % 10) % 10",
    ].join("\n"), { x: M + 0.2, y: CT + 0.15, w: cw - 0.4, h: CB - CT - 0.3, fontSize: 10.5, fontFace: "Courier New", color: "D7E9E3", paraSpaceAfter: 0 });
    const x2 = M + cw + 0.35, w2 = W - M - x2;
    const rows = [
      ["Gửi lên", "Kết quả"],
      ["tên \"Xi măng PCB50\", mã để trống", "201 · cấp XM-0001"],
      ["tên \"xi mang  pcb50\", ĐVT \"Bao\"", "409 · đã có mã XM-0001"],
      ["dòng đơn mua \"Xi măng PCB30 bao 50 kg\"", "201 · cấp XM-0002"],
      ["mã gõ tay \"Xi măng 50\"", "422 · có dấu, khoảng trắng"],
      ["mã vạch 2000000000016", "422 · sai chữ số kiểm tra"],
      ["đổi XM-PCB40 thành XM-PCB41", "409 · không được đổi mã"],
      ["tra 2000000000015", "200 · OC-M6"],
    ];
    tbl(s, rows, { x: x2, y: CT - 0.05, w: w2, colW: [3.3, w2 - 3.3], fontSize: 12, rowH: 0.6, mono: [0] });
  }

  // 20. Công cụ
  {
    const s = slide(3, "Công cụ và code", "Công cụ dùng trong đồ án", "Chọn công cụ nhẹ, chạy được trên một máy, đủ để thể hiện các nguyên tắc SOA");
    const rows = [
      ["Công cụ", "Dùng để", "Ở đâu trong đồ án"],
      ["Python 3, FastAPI", "Viết 8 dịch vụ REST, tự sinh tài liệu OpenAPI", "*/main.py, /docs từng dịch vụ"],
      ["Pydantic", "Kiểm dữ liệu vào, sai trả 422", "MasterCode, Gtin, ReceiveLine"],
      ["SQLite", "Mỗi dịch vụ một DB; UNIQUE, BEGIN IMMEDIATE", "data/*.db"],
      ["httpx", "Dịch vụ gọi nhau, có timeout", "purchasing, sales, gateway"],
      ["PyJWT, PBKDF2", "Đăng nhập, mang vai trò trong token", "auth, common/security.py"],
      ["segno", "In mã QR trên nhãn kiện", "shipping_service: labels/print"],
      ["pytest", "149 test tự động", "tests/"],
      ["Prometheus", "Giám sát tám dịch vụ (chạy thật bằng Homebrew)", "scripts/monitor_start.sh"],
      ["Grafana, Docker Compose", "Dashboard, đóng gói cả hệ thống (có cấu hình, chưa chạy thật)", "docker-compose.yml"],
      ["Mermaid", "Vẽ 15 sơ đồ từ văn bản; 5 use case vẽ bằng script", "docs/diagrams"],
    ];
    tbl(s, rows, { x: M, y: CT - 0.05, w: CW, colW: [2.9, 4.85, CW - 7.75], fontSize: 12, rowH: 0.44, mono: [2] });
  }

  // 21. Giám sát
  {
    const s = slide(3, "Công cụ và code", "Giám sát tám dịch vụ bằng Prometheus", "Chạy thật trên bộ dữ liệu tạm ngày 02/12/2026: cố tình tắt reporting gần một phút rồi bật lại");
    const f = diagram(s, "prometheus-chay-that.png", M, CT, 7.0, CB - CT, "Biểu đồ số liệu Prometheus khi tắt dịch vụ reporting", false);
    const x2 = M + f.w + 0.4, w2 = W - M - x2;
    const g = diagram(s, "prometheus-down.png", x2, CT, w2, 1.3, "Trang Target health của Prometheus báo reporting DOWN", false);
    txt(s, "Target health lúc tắt: reporting 0/1 up, connection refused", { x: x2, y: CT + g.h + 0.12, w: w2, h: 0.3, fontSize: 11.5, bold: true, color: C.text2 });
    await iconRows(s, [
      ["LuGauge", "Mỗi dịch vụ gắn instrumentator (một dòng code), tự mở /metrics: đếm request, đo độ trễ theo endpoint"],
      ["LuDatabase", "Prometheus kéo /metrics của tám dịch vụ 15 giây một lần (bộ chạy thử 5 giây), chỉ nghe ở 127.0.0.1"],
      ["LuTriangleAlert", "Tắt reporting: 5 giây sau up = 0, sum(up) từ 8 còn 7; gateway trả 503 cho lời gọi báo cáo, dịch vụ khác vẫn chạy", "amber"],
      ["LuInfo", "Grafana: có cấu hình dashboard trong bản Docker Compose, máy demo chưa cài"],
    ], x2, CT + g.h + 0.6, w2, 0.98, 12.5);
  }

  // 22. Kết quả
  pres.addSection({ title: "Kết quả" });
  {
    const s = slide(4, "Kết quả", "Kiểm thử tự động và chạy thật qua gateway", "Chạy trên bộ dữ liệu tạm ngày 02/12/2026, không động vào dữ liệu demo");
    card(s, M, CT, 3.2, CB - CT, C.text2);
    txt(s, "149", { x: M, y: CT + 0.4, w: 3.2, h: 1.5, fontSize: 84, bold: true, color: C.background1, align: "center", valign: "middle" });
    txt(s, "test pytest đạt", { x: M, y: CT + 1.95, w: 3.2, h: 0.5, fontSize: 20, bold: true, color: C.accent2, align: "center" });
    txt(s, "47 test mới cho mã tự sinh, nguồn lô, chứng từ in, thuế GTGT, vận chuyển, chống giao nhầm", { x: M + 0.25, y: CT + 2.65, w: 2.7, h: 1.5, fontSize: 13.5, color: C.accent5, align: "center" });
    const cols = [
      ["Đã kiểm chứng", "LuCircleCheck", "teal", [
        "Mã tự sinh XM-0001; gõ lại khác dấu → 409; dòng đơn mua hàng mới → XM-0002.",
        "PO-2026-00001: 48 đạt, 2 rách → KN, PN, 8.060.000 đ. Xuất 50 bao: 12 DK-2026 rồi 38 L2612.",
        "SO-2026-00001 qua đủ bốn chốt; hàng lạ, sai lô, kiện lạ, sai mã đều bị chặn.",
        "Giao hỏng → hoàn kho đúng lô, HK-2026-00001; đơn không tính doanh thu.",
        "Tắt reporting: Prometheus báo DOWN sau 5 giây. MUA_HANG gọi nhập kho → 403.",
      ]],
      ["Tìm ra và đã sửa", "LuBug", "amber", [
        "Gateway chưa chuyển header Idempotency-Key: gửi lại qua gateway có thể xuất hai lần. Đã sửa, thêm test.",
        "Bấm hai lần nút Nhập kho thì ghi hai phiếu. Đã khóa nút và gửi khóa chống trùng cho mỗi lần nhập.",
      ]],
    ];
    const cx0 = M + 3.2 + 0.4, cw = (W - M - cx0 - 0.35) / 2;
    for (let c = 0; c < 2; c++) {
      const x = cx0 + c * (cw + 0.35);
      txt(s, cols[c][0], { x, y: CT, w: cw, h: 0.45, bold: true, fontSize: 18, color: c ? C.accent2 : C.accent1 });
      for (let i = 0; i < cols[c][3].length; i++) {
        const y = CT + 0.6 + i * (c ? 1.25 : 0.86);
        await badge(s, x, y, 0.4, cols[c][1], cols[c][2]);
        txt(s, cols[c][3][i], { x: x + 0.55, y: y - 0.03, w: cw - 0.55, h: c ? 1.2 : 0.84, fontSize: 13 });
      }
    }
    const y = CT + 3.35, x = cx0 + cw + 0.35;
    card(s, x, y, cw, CB - y, "FBF1E1");
    txt(s, [
      { text: "Chưa kiểm chứng: ", options: { bold: true, color: C.accent2 } },
      { text: "chạy bằng Docker, Grafana, nối hãng vận chuyển thật (GHN staging), kiểm thử tải, cảnh báo tự động." },
    ], { x: x + 0.2, y: y + 0.1, w: cw - 0.4, h: CB - y - 0.2, fontSize: 13.5, valign: "middle" });
  }

  // 22. Kết luận
  {
    const s = pres.addSlide({ masterName: "TIEU_DE", sectionTitle: "Kết quả" });
    s.addText("Các ý chính của bài", { x: M, y: 0.55, w: 7, h: 0.7, fontSize: 34, bold: true, color: C.background1, margin: 0, isTextBox: true });
    const sum = [
      ["Đề tài", "Phần mềm quản lý cửa hàng vật liệu xây dựng, tám dịch vụ, trọng tâm là quản lý mã hàng từ lúc mua tới lúc giao."],
      ["Vấn đề", "Hàng không định danh rõ, không chứng từ, giao không kiểm; dữ liệu chia nhiều dịch vụ."],
      ["Giải pháp", "Mã tự sinh chống trùng, bốn lớp định danh, kiểm nghiệm, FEFO, Saga, bốn chốt khi giao."],
      ["Công cụ", "FastAPI, Pydantic, SQLite, httpx, JWT, segno; Prometheus giám sát; quy tắc mã chung một chỗ."],
      ["Tiếp theo", "Nối GHN staging, kiểm kê, in nhãn mã vạch vật tư, cài Grafana, chạy Docker thật."],
    ];
    for (let i = 0; i < sum.length; i++) {
      const y = 1.55 + i * 0.98;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y, w: 1.75, h: 0.72, rectRadius: 0.1, fill: { color: i === 4 ? C.accent2 : C.accent1 }, line: { type: "none" } });
      txt(s, sum[i][0], { x: M, y, w: 1.75, h: 0.72, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle" });
      txt(s, sum[i][1], { x: M + 2.0, y, w: 6.0, h: 0.72, fontSize: 15.5, color: C.background1, valign: "middle" });
    }
    card(s, 8.95, 1.55, W - M - 8.95, 4.65, C.accent1);
    txt(s, "Cảm ơn thầy và các bạn đã lắng nghe", { x: 9.3, y: 2.0, w: W - M - 9.65, h: 2.0, fontSize: 28, bold: true, color: C.background1 });
    txt(s, "Hỏi đáp", { x: 9.3, y: 5.0, w: W - M - 9.65, h: 0.8, fontSize: 26, bold: true, color: C.accent2 });
    s.addNotes(SPEECH[idx++].text);
  }

  // Phụ lục
  pres.addSection({ title: "Phụ lục" });
  const APP = [
    ["16-quy-trinh-nhap-kho.png", "Phụ lục A · Quy trình nhập kho chuẩn (Hình 5)"],
    ["24-quy-trinh-giao-hang.png", "Phụ lục N · Quy trình xuất kho, giao hàng chuẩn (Hình 20)"],
    ["14-nhan-hang.png", "Phụ lục B · Tuần tự nhận hàng có kiểm nghiệm (Hình 6)"],
    ["10-kien-truc.png", "Phụ lục C · Kiến trúc dịch vụ (Hình 3)"],
    ["11-erd.png", "Phụ lục D · Dữ liệu mã hàng và nhập kho (Hình 4)"],
    ["23-erd-ban-giao.png", "Phụ lục K · Dữ liệu bán hàng và giao hàng (Hình 17)"],
    ["19-hanh-trinh-ma-hang.png", "Phụ lục E · Từ đơn mua tới hàng có mã trên kệ (Hình 13)"],
    ["22-giao-hang-chong-nham.png", "Phụ lục J · Giao hàng qua bốn chốt kiểm (Hình 16)"],
    ["05-ban-hang.png", "Phụ lục L · Use case phân hệ Bán hàng (Hình 18)"],
    ["07-van-chuyen.png", "Phụ lục M · Use case phân hệ Vận chuyển (Hình 19)"],
    ["20-quy-tac-ma.png", "Phụ lục F · Tạo và kiểm mã vật tư (Hình 14)"],
    ["12-docker.png", "Phụ lục G · Triển khai Docker Compose (Hình 11)"],
    ["17-xuat-kho-fefo.png", "Phụ lục H · Xuất kho theo FEFO (Hình 8)"],
    ["21-giam-sat.png", "Phụ lục I · Giám sát bằng Prometheus (Hình 15)"],
  ];
  for (const [file, title] of APP) {
    const s = pres.addSlide({ masterName: "NOI_DUNG", sectionTitle: "Phụ lục" });
    s.addText(title, { placeholder: "title" });
    diagram(s, file, M, 1.3, CW, 6.75 - 1.3, title);
    s.addNotes("Slide phụ lục. Không trình bày trong bài nói, chỉ mở khi thầy hỏi tới sơ đồ này. Bản in khổ lớn nằm trong thư mục sơ đồ để photo.");
  }
  if (idx !== SPEECH.length) throw new Error(`Số slide ${idx} khác số đoạn lời nói ${SPEECH.length}`);
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("OK", OUT, idx, "slides");
})().catch((e) => { console.error(e); process.exit(1); });
