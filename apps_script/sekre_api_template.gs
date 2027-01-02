/**
 * OCR Arsip — Template Apps Script API (Sekretariat: KK + DIB)
 *
 * Cara pasang (sekali per spreadsheet / tim):
 * 1. Buka Google Spreadsheet KK (atau buat project Apps Script terpisah),
 *    klik Extensions → Apps Script, lalu hapus isi bawaan dan paste file ini.
 * 2. Buka Project Settings → Script Properties, tambahkan properti:
 *      - KK_SPREADSHEET_ID  : ID spreadsheet KK (fallback kedua tahun)
 *      - KK_SPREADSHEET_ID_2026 : ID spreadsheet KK format 2026 (opsional)
 *      - KK_SPREADSHEET_ID_2027 : ID spreadsheet KK format 2027 (opsional)
 *      - DIB_SPREADSHEET_ID : ID spreadsheet Draft Pemberkasan / Master DIB
 *      - SEKRE_API_TOKEN    : Token rahasia (pakai tombol "Buat Token" di aplikasi)
 *    Bila properti per tahun diisi, tahun format agenda menentukan spreadsheet
 *    mana yang ditulis; bila kosong, KK_SPREADSHEET_ID dipakai untuk keduanya.
 * 3. Klik Deploy → New deployment → pilih jenis "Web app":
 *      - Execute as : Me
 *      - Who has access : Anyone (dilindungi SEKRE_API_TOKEN)
 * 4. Salin Web App URL (.../exec) dan Token ke Pengaturan Sekretariat di aplikasi,
 *    lalu klik "Tes Koneksi".
 *
 * CATATAN: Uji dulu di SALINAN spreadsheet sebelum diarahkan ke spreadsheet produksi.
 */

const API_VERSION = '1.0.0';
const MAX_BODY_BYTES = 262144; // 256 KB
const MAX_ITEMS = 20;
const IDEMPOTENCY_PREFIX = 'REQ_';
const IDEMPOTENCY_INDEX_KEY = 'REQ_INDEX_LIST';
const IDEMPOTENCY_KEEP = 80;

const CONFIG = Object.freeze({
  PROP: Object.freeze({
    KK_ID: 'KK_SPREADSHEET_ID',
    KK_ID_2026: 'KK_SPREADSHEET_ID_2026',
    KK_ID_2027: 'KK_SPREADSHEET_ID_2027',
    DIB_ID: 'DIB_SPREADSHEET_ID',
    TOKEN: 'SEKRE_API_TOKEN',
    FORMULA_CACHE: 'OCR_ARSIP_FORMULA_ENGINES'
  }),
  KK: Object.freeze({
    SHEET: 'DISPOSISI',
    HEADER_SIGNATURE: Object.freeze(['Tanggal', 'Nomor Agenda', 'Hal', 'Sifat', 'Klasifikasi Surat']),
    HEADER_SCAN_ROWS: 10,
    PAYLOAD_COLS: Object.freeze([1, 3, 4, 5, 6, 7, 8, 13, 14, 16]),
    NUMBER_COL: 2,
    DATE_FORMAT: 'dd/mm/yyyy',
    JENIS_SURAT_2027: Object.freeze([
      'Nota Dinas', 'Surat', 'Undangan', 'Surat Perintah',
      'Surat Keputusan', 'Surat Edaran', 'Surat Tugas'
    ]),
    HEADERS: Object.freeze({
      2026: Object.freeze([
        'Tanggal', 'Nomor Agenda', 'Tanggal Surat', 'Asal Surat', 'Nomor Surat',
        'Hal', 'Lampiran', 'Jenis Surat', 'Sifat', 'Klasifikasi Surat',
        'Tingkat Perkembangan', 'Kategori', 'Tanggal Disposisi',
        'Nomor Surat Tugas', 'Digitalisai', 'Link Digitalisai', 'Arsip',
        'Link Arsip', 'Tamu', 'Tanggal Pelaksanaan', 'Waktu', 'Tempat',
        'Bentuk Surat'
      ]),
      2027: Object.freeze([
        'Tanggal', 'Nomor Agenda', 'Tanggal Surat', 'Asal Surat', 'Nomor Surat',
        'Hal', 'Lampiran', 'Jenis Surat', 'Sifat', 'Klasifikasi Surat',
        'Tingkat Perkembangan', 'Kategori', 'Tanggal Disposisi', 'Tujuan',
        'Nomor Surat Tugas', 'Digitalisai', 'Link Arsip', 'Tamu',
        'Tanggal Pelaksanaan', 'Waktu', 'Tempat', 'Status', 'Metode',
        'Bentuk Surat'
      ])
    }),
    COL: Object.freeze({
      A: 1, B: 2, C: 3, D: 4, E: 5, F: 6, G: 7, H: 8, I: 9, J: 10,
      K: 11, L: 12, M: 13, N: 14, O: 15, P: 16, Q: 17, W: 23, X: 24
    }),
    VALIDATIONS: Object.freeze([
      { col: 9, type: 'list', values: ['Penting', 'Rahasia', 'Segera', 'Biasa'] },
      { col: 11, type: 'list', values: ['Asli', 'Copy'] },
      { col: 12, type: 'list', values: ['Ekstern', 'Intern'] }
    ])
  }),
  DIB: Object.freeze({
    SHEET: 'Master DIB',
    HEADER_SIGNATURE: Object.freeze(['No. Berkas', 'Kode Klasifikasi Master', 'Uraian Informasi']),
    HEADER_SCAN_ROWS: 25,
    PAYLOAD_COLS: Object.freeze([1, 5, 6, 7, 8, 10]),
    NUMBER_COL: 1,
    ITEM_COL: 6,
    MAX_COL: 20,
    DATE_COLS: Object.freeze([8]),
    DATE_FORMAT: 'mm/dd/yyyy',
    COL: Object.freeze({
      A: 1, B: 2, C: 3, D: 4, E: 5, F: 6, G: 7, H: 8, I: 9, J: 10,
      K: 11, L: 12, M: 13, N: 14, O: 15, P: 16, Q: 17, R: 18, S: 19, T: 20
    }),
    VALIDATIONS: Object.freeze([
      { col: 2, type: 'master', key: 'KLAS' },
      { col: 9, type: 'list', values: ['Asli', 'Copy', 'Asli & Copy'] }
    ])
  }),
  MASTER: Object.freeze({
    KLAS_SHEET: 'Master Klas JRA SKKAAD',
    KLAS_FIRST_ROW: 8,
    KLAS_COL: 2,
    KLAS_LAST_ROW: 1400,
    UNIT_SHEET: 'Master UP',
    UNIT_FIRST_ROW: 1,
    UNIT_COL: 1,
    UNIT_LAST_SCAN: 200
  }),
  FORMULA: Object.freeze({
    MASTER_RANGE: "'Master Klas JRA SKKAAD'!$B$8:$H$1400",
    SCRATCH_ROW: 1,
    SCRATCH_COL: 60
  })
});

function doGet() {
  return jsonOut_({
    ok: true,
    service: 'ocr-arsip-sekre-api',
    version: API_VERSION,
    time: new Date().toISOString()
  });
}

function doPost(e) {
  let requestId = '';
  try {
    const raw = (e && e.postData && e.postData.contents) ? String(e.postData.contents) : '';
    if (!raw) return jsonOut_({ ok: false, error: 'Body JSON kosong.' });
    if (raw.length > MAX_BODY_BYTES) {
      return jsonOut_({ ok: false, error: 'Ukuran payload melebihi batas.' });
    }

    let req;
    try {
      req = JSON.parse(raw);
    } catch (err) {
      return jsonOut_({ ok: false, error: 'Format JSON tidak valid.' });
    }

    requestId = clean_(req.requestId);
    const token = clean_(req.token);
    if (!verifyToken_(token)) {
      return jsonOut_({ ok: false, requestId: requestId, error: 'Token API tidak valid.' });
    }

    const action = clean_(req.action).toLowerCase();
    if (action === 'status') {
      const info = testConnection_();
      return jsonOut_(Object.assign({
        ok: true,
        service: 'ocr-arsip-sekre-api',
        version: API_VERSION,
        requestId: requestId,
        time: new Date().toISOString()
      }, info));
    }

    if (action === 'save') {
      if (!requestId || requestId.length < 8) {
        return jsonOut_({ ok: false, requestId: requestId, error: 'requestId wajib diisi (min 8 karakter).' });
      }
      const res = handleSave_(req.payload, requestId);
      return jsonOut_(res);
    }

    return jsonOut_({ ok: false, requestId: requestId, error: 'Aksi tidak dikenal: ' + action });
  } catch (err) {
    return jsonOut_({
      ok: false,
      requestId: requestId,
      error: (err && err.message) ? String(err.message) : String(err)
    });
  }
}

function jsonOut_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function clean_(v) {
  return String(v === null || v === undefined ? '' : v).trim();
}

function hasValue_(v) {
  return v !== '' && v !== null && v !== undefined;
}

function isValidHttpUrl_(value) {
  const s = clean_(value);
  if (!s) return true;
  return /^https?:\/\/[^\s/$.?#].[^\s]*$/i.test(s);
}

function verifyToken_(provided) {
  const expected = clean_(PropertiesService.getScriptProperties().getProperty(CONFIG.PROP.TOKEN));
  if (!expected || !provided || provided.length !== expected.length) return false;
  let diff = 0;
  for (let i = 0; i < expected.length; i++) {
    diff |= expected.charCodeAt(i) ^ provided.charCodeAt(i);
  }
  return diff === 0;
}

function getSpreadsheet_(which, year) {
  let propKey = which === 'KK' ? CONFIG.PROP.KK_ID : CONFIG.PROP.DIB_ID;
  if (which === 'KK' && (year === 2026 || year === 2027)) {
    const perYear = clean_(PropertiesService.getScriptProperties().getProperty(
      year === 2026 ? CONFIG.PROP.KK_ID_2026 : CONFIG.PROP.KK_ID_2027));
    if (perYear) propKey = year === 2026 ? CONFIG.PROP.KK_ID_2026 : CONFIG.PROP.KK_ID_2027;
  }
  const id = clean_(PropertiesService.getScriptProperties().getProperty(propKey));
  if (!id) throw new Error('Script Property ' + propKey + ' belum diisi.');
  return SpreadsheetApp.openById(id);
}

function validateKkHeader_(sheet, headerRow, formatYear) {
  const expected = (CONFIG.KK.HEADERS[formatYear] || []).map(normalizeHeader_);
  if (!expected.length) return;
  const cols = Math.min(Math.max(sheet.getLastColumn(), 1), 30);
  const found = sheet
    .getRange(headerRow, 1, 1, cols)
    .getDisplayValues()[0]
    .map(normalizeHeader_)
    .filter(function (v) { return v; });
  if (!found.length) return;
  const signature = CONFIG.KK.HEADER_SIGNATURE.map(normalizeHeader_);
  if (!signature.every(function (name) { return found.indexOf(name) !== -1; })) {
    return; // bukan header KK yang dikenali; biarkan penulisan lanjut
  }
  for (let i = 0; i < expected.length; i++) {
    if (i >= found.length || found[i] !== expected[i]) {
      throw new Error(
        'Header sheet DISPOSISI tidak cocok dengan format KK ' + formatYear +
        ' (kolom ' + String.fromCharCode(65 + i) + ': diharapkan "' +
        (CONFIG.KK.HEADERS[formatYear][i] || '-') + '", ditemukan "' +
        (found[i] || '-') + '"). Periksa spreadsheet atau pilih format tahun lain.'
      );
    }
  }
}

function requireSheet_(ss, name) {
  const sh = ss.getSheetByName(name);
  if (!sh) throw new Error('Sheet "' + name + '" tidak ditemukan di ' + ss.getName() + '.');
  return sh;
}

function normalizeHeader_(v) {
  return clean_(v).toLowerCase().replace(/\s+/g, ' ').replace(/digitalisasi/g, 'digitalisai');
}

function findHeaderRow_(sheet, signature, scanRows) {
  const limit = Math.min(scanRows || 25, Math.max(sheet.getLastRow(), 1));
  const cols = Math.min(Math.max(sheet.getLastColumn(), 1), 30);
  const values = sheet.getRange(1, 1, limit, cols).getDisplayValues();
  for (let r = 0; r < values.length; r++) {
    const cells = values[r].map(normalizeHeader_);
    const ok = signature.every(function (name) {
      const target = normalizeHeader_(name);
      return cells.some(function (cell) { return cell === target; });
    });
    if (ok) return r + 1;
  }
  throw new Error('Header tidak ditemukan di sheet "' + sheet.getName() + '".');
}

function getSheetState_(sheet, cfg) {
  const headerRow = findHeaderRow_(sheet, cfg.HEADER_SIGNATURE, cfg.HEADER_SCAN_ROWS);
  const firstDataRow = headerRow + 1;
  const lastRow = Math.max(sheet.getLastRow(), firstDataRow);
  const numCols = Math.max.apply(null, cfg.PAYLOAD_COLS.concat([cfg.NUMBER_COL]));
  let lastPayloadRow = firstDataRow - 1;
  let lastPayloadNumber = 0;

  if (lastRow >= firstDataRow) {
    const values = sheet.getRange(firstDataRow, 1, lastRow - firstDataRow + 1, numCols).getValues();
    for (let i = 0; i < values.length; i++) {
      const row = values[i];
      const isPayload = cfg.PAYLOAD_COLS.some(function (c) { return hasValue_(row[c - 1]); });
      if (!isPayload) continue;
      lastPayloadRow = firstDataRow + i;
      const n = Number(row[cfg.NUMBER_COL - 1]);
      if (Number.isFinite(n) && n > 0) lastPayloadNumber = Math.floor(n);
    }
  }
  return {
    headerRow: headerRow,
    firstDataRow: firstDataRow,
    lastPayloadRow: lastPayloadRow,
    nextRow: lastPayloadRow + 1,
    nextNumber: lastPayloadNumber + 1
  };
}

function testConnection_() {
  const kk = getSpreadsheet_('KK');
  const dib = getSpreadsheet_('DIB');
  const kkSh = requireSheet_(kk, CONFIG.KK.SHEET);
  const dibSh = requireSheet_(dib, CONFIG.DIB.SHEET);
  const kkState = getSheetState_(kkSh, CONFIG.KK);
  const dibState = getSheetState_(dibSh, CONFIG.DIB);
  const years = {};
  [2026, 2027].forEach(function (year) {
    try {
      const ss = getSpreadsheet_('KK', year);
      const sh = requireSheet_(ss, CONFIG.KK.SHEET);
      validateKkHeader_(sh, findHeaderRow_(sh, CONFIG.KK.HEADER_SIGNATURE, CONFIG.KK.HEADER_SCAN_ROWS), year);
      years[year] = { spreadsheetName: ss.getName(), ok: true };
    } catch (err) {
      years[year] = { ok: false, error: String(err && err.message ? err.message : err) };
    }
  });
  return {
    kk: {
      spreadsheetName: kk.getName(),
      sheetName: kkSh.getName(),
      headerRow: kkState.headerRow,
      nextRow: kkState.nextRow,
      nextNumber: kkState.nextNumber,
      perYear: years
    },
    dib: {
      spreadsheetName: dib.getName(),
      sheetName: dibSh.getName(),
      headerRow: dibState.headerRow,
      nextRow: dibState.nextRow,
      nextNumber: dibState.nextNumber
    }
  };
}

function getCachedRequestResult_(requestId) {
  const raw = PropertiesService.getScriptProperties().getProperty(IDEMPOTENCY_PREFIX + requestId);
  if (!raw) return null;
  try { return JSON.parse(raw); } catch (e) { return null; }
}

function storeRequestResult_(requestId, result) {
  const props = PropertiesService.getScriptProperties();
  props.setProperty(IDEMPOTENCY_PREFIX + requestId, JSON.stringify(result));
  let list = [];
  try {
    list = JSON.parse(props.getProperty(IDEMPOTENCY_INDEX_KEY) || '[]');
    if (!Array.isArray(list)) list = [];
  } catch (e) { list = []; }
  list.push(requestId);
  while (list.length > IDEMPOTENCY_KEEP) {
    const old = list.shift();
    props.deleteProperty(IDEMPOTENCY_PREFIX + old);
  }
  props.setProperty(IDEMPOTENCY_INDEX_KEY, JSON.stringify(list));
}

function dateToSerial_(text) {
  const s = clean_(text);
  if (!s) throw new Error('Tanggal wajib diisi.');
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) throw new Error('Format tanggal harus YYYY-MM-DD (diterima: "' + s + '").');
  const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) {
    throw new Error('Tanggal kalender tidak valid: "' + s + '".');
  }
  return dt.getTime() / 86400000 + 25569;
}

function detectFormulaEngine_(sheet) {
  const cell = sheet.getRange(CONFIG.FORMULA.SCRATCH_ROW, CONFIG.FORMULA.SCRATCH_COL);
  const backupFormula = cell.getFormula();
  const backupValue = cell.getValue();
  let sep = null;
  [',', ';'].forEach(function (candidate) {
    if (sep !== null) return;
    try {
      cell.setFormula('=MID("PROBEARSIP"' + candidate + '1' + candidate + '5)');
      SpreadsheetApp.flush();
      if (clean_(cell.getValue()).toUpperCase() === 'PROBE') sep = candidate;
    } catch (e) {}
  });
  let regex = false;
  if (sep !== null) {
    try {
      cell.setFormula('=IFERROR(REGEXEXTRACT("AB.12.34"' + sep + '"^[A-Z]{2}\\.[0-9]{2}\\.[0-9]{2}")' + sep + '"NONE")');
      SpreadsheetApp.flush();
      regex = clean_(cell.getValue()) === 'AB.12.34';
    } catch (e) { regex = false; }
  }
  if (backupFormula) cell.setFormula(backupFormula);
  else if (hasValue_(backupValue)) cell.setValue(backupValue);
  else cell.clearContent();
  SpreadsheetApp.flush();
  return { sep: sep || ',', regex: regex };
}

function getFormulaEngine_(sheet) {
  const props = PropertiesService.getScriptProperties();
  const key = sheet.getParent().getId() + '::' + sheet.getSheetId();
  let cache = {};
  try { cache = JSON.parse(props.getProperty(CONFIG.PROP.FORMULA_CACHE) || '{}'); } catch (e) { cache = {}; }
  if (cache[key] && (cache[key].sep === ',' || cache[key].sep === ';')) return cache[key];
  const detected = detectFormulaEngine_(sheet);
  cache[key] = detected;
  props.setProperty(CONFIG.PROP.FORMULA_CACHE, JSON.stringify(cache));
  return detected;
}

function buildKkClassificationFormula_(row, engine) {
  const s = engine.sep;
  const E = 'E' + row;
  const cleaned = 'SUBSTITUTE(' + E + s + 'CHAR(160)' + s + '" ")';
  if (engine.regex) {
    return '=IF(' + E + '="","",IFERROR(REGEXEXTRACT(' + cleaned + s +
      '"^[0-9]+/([A-Z]{2}\\.[0-9]{2}\\.[0-9]{2})")' + s + '""))';
  }
  const p = 'FIND("/"' + s + cleaned + ')';
  const q = 'FIND("/"' + s + cleaned + s + p + '+1)';
  return '=IF(' + E + '="","",IFERROR(MID(' + cleaned + s + p + '+1' + s +
    q + '-' + p + '-1)' + s + '""))';
}

function buildDibFormulas_(row, engine) {
  const s = engine.sep;
  const B = 'B' + row;
  const C = '$C' + row;
  const ABS_B = '$B' + row;
  const master = CONFIG.FORMULA.MASTER_RANGE;
  const code = engine.regex
    ? 'IFERROR(REGEXEXTRACT(' + B + s + '"^[A-Z]{2}\\.[0-9]{2}\\.[0-9]{2}")' + s + 'LEFT(' + B + s + '8))'
    : 'LEFT(' + B + s + '8)';
  const lookup = function (key, colIndex) {
    return '=IF(' + key + '="","",IFERROR(VLOOKUP(' + key + s + master + s +
      colIndex + s + 'FALSE)' + s + '""))';
  };
  return {
    C: '=IF(' + B + '="","",' + code + ')',
    D: lookup(C, 2),
    M: lookup(ABS_B, 4),
    N: lookup(ABS_B, 5),
    O: lookup(ABS_B, 6),
    P: lookup(ABS_B, 7)
  };
}

function snapshotRows_(sheet, firstRow, count, numCols) {
  const range = sheet.getRange(firstRow, 1, count, numCols);
  return {
    sheet: sheet,
    firstRow: firstRow,
    count: count,
    numCols: numCols,
    values: range.getValues(),
    formulas: range.getFormulas(),
    formats: range.getNumberFormats(),
    richTexts: range.getRichTextValues()
  };
}

function restoreRows_(snap) {
  if (!snap) return;
  const sh = snap.sheet;
  const range = sh.getRange(snap.firstRow, 1, snap.count, snap.numCols);
  range.clearContent();
  const combined = [];
  for (let r = 0; r < snap.count; r++) {
    const row = [];
    for (let c = 0; c < snap.numCols; c++) {
      row.push(snap.formulas[r][c] ? snap.formulas[r][c] : snap.values[r][c]);
    }
    combined.push(row);
  }
  range.setValues(combined);
  range.setNumberFormats(snap.formats);
  SpreadsheetApp.flush();
}

function ensureRows_(sheet, neededRow) {
  if (neededRow <= sheet.getMaxRows()) return;
  sheet.insertRowsAfter(sheet.getMaxRows(), neededRow - sheet.getMaxRows());
}

function copyRowFormats_(sheet, sourceRow, firstRow, count, numCols) {
  if (!sourceRow || sourceRow < 1 || !count) return;
  sheet.getRange(sourceRow, 1, 1, numCols)
    .copyTo(sheet.getRange(firstRow, 1, count, numCols), { formatOnly: true });
}

function applyValidations_(sheet, rules, firstRow, count, sourceRow) {
  rules.forEach(function (rule) {
    const dest = sheet.getRange(firstRow, rule.col, count, 1);
    if (sourceRow && sourceRow >= 1) {
      const src = sheet.getRange(sourceRow, rule.col);
      const srcDv = src.getDataValidation();
      if (srcDv) dest.setDataValidation(srcDv);
      dest.setBackground(src.getBackground());
      dest.setFontColor(src.getFontColor());
      if (srcDv) return;
    }
    let builder;
    if (rule.type === 'list') {
      builder = SpreadsheetApp.newDataValidation().requireValueInList(rule.values, true);
    } else if (rule.type === 'master') {
      const master = requireSheet_(getSpreadsheet_('DIB'), CONFIG.MASTER.KLAS_SHEET);
      builder = SpreadsheetApp.newDataValidation().requireValueInRange(
        master.getRange(
          CONFIG.MASTER.KLAS_FIRST_ROW,
          CONFIG.MASTER.KLAS_COL,
          CONFIG.MASTER.KLAS_LAST_ROW - CONFIG.MASTER.KLAS_FIRST_ROW + 1,
          1
        ),
        true
      );
    } else {
      return;
    }
    dest.setDataValidation(builder.setAllowInvalid(false).build());
  });
}

function setHyperlink_(sheet, col, row, text, url) {
  const cleanUrl = clean_(url);
  if (!cleanUrl) return;
  const rt = SpreadsheetApp.newRichTextValue()
    .setText(clean_(text) || cleanUrl)
    .setLinkUrl(cleanUrl)
    .build();
  sheet.getRange(row, col).setRichTextValue(rt);
}

function handleSave_(payload, requestId) {
  if (!payload || typeof payload !== 'object') throw new Error('Payload tidak valid.');
  const common = payload.common || {};
  const items = Array.isArray(payload.items) ? payload.items : [];
  if (!items.length || items.length > MAX_ITEMS) {
    throw new Error('Jumlah item harus antara 1 sampai ' + MAX_ITEMS + '.');
  }

  const linkUrl = clean_(common.link_url);
  if (!isValidHttpUrl_(linkUrl)) {
    throw new Error('Link digitalisasi harus URL http:// atau https://.');
  }

  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  let snapKK = null;
  let snapDIB = null;

  try {
    const cached = getCachedRequestResult_(requestId);
    if (cached) return Object.assign({ deduplicated: true }, cached);

    // Tahun format ditentukan dari tanggal agenda (kolom A), fallback tanggal
    // surat. Override eksplisit dari aplikasi dihormati.
    const explicitYear = Number(common.format_year);
    const agendaYearMatch = String(common.tanggal_agenda || '').match(/20\d{2}/);
    const suratYearMatch = String(
      common.tanggal_surat || common.tanggal_agenda || ''
    ).match(/20\d{2}/);
    const agendaYear = agendaYearMatch ? Number(agendaYearMatch[0]) : 0;
    const suratYear = suratYearMatch ? Number(suratYearMatch[0]) : 0;
    let formatYear;
    if (explicitYear === 2026 || explicitYear === 2027) {
      formatYear = explicitYear;
    } else if (agendaYear) {
      formatYear = agendaYear >= 2027 ? 2027 : 2026;
    } else {
      formatYear = suratYear >= 2027 ? 2027 : 2026;
    }

    const kkSh = requireSheet_(getSpreadsheet_('KK', formatYear), CONFIG.KK.SHEET);
    const dibSh = requireSheet_(getSpreadsheet_('DIB'), CONFIG.DIB.SHEET);
    const kkState = getSheetState_(kkSh, CONFIG.KK);
    const dibState = getSheetState_(dibSh, CONFIG.DIB);
    // Header harus cocok sebelum menulis agar data tidak masuk ke kolom salah.
    validateKkHeader_(kkSh, kkState.headerRow, formatYear);

    const agendaNumber = Number(common.agenda_number) || kkState.nextNumber;
    const noBerkas = Number(common.no_berkas) || dibState.nextNumber;
    if (!Number.isInteger(agendaNumber) || agendaNumber < 1) throw new Error('Nomor agenda tidak valid.');
    if (!Number.isInteger(noBerkas) || noBerkas < 1) throw new Error('No. berkas tidak valid.');
    // Nomor agenda unik per tahun; spreadsheet per tahun mencegah bentrok antar
    // tahun, pemeriksaan ini mencegah dobel di dalam satu spreadsheet.
    if (Number(common.agenda_number)) {
      const rows = Math.max(kkState.nextRow - kkState.firstDataRow, 0);
      if (rows > 0) {
        const existing = kkSh
          .getRange(kkState.firstDataRow, CONFIG.KK.NUMBER_COL, rows, 1)
          .getValues();
        for (let i = 0; i < existing.length; i++) {
          if (Math.floor(Number(existing[i][0])) === agendaNumber) {
            throw new Error(
              'Nomor agenda ' + agendaNumber + ' sudah ada di baris ' +
              (kkState.firstDataRow + i) + ' (format KK ' + formatYear + ').'
            );
          }
        }
      }
    }

    const kode = clean_(common.kode_klasifikasi).toUpperCase();
    if (!kode) throw new Error('Kode klasifikasi wajib diisi.');

    const agendaSerial = dateToSerial_(common.tanggal_agenda || common.tanggal_surat);
    const kkSuratSerial = dateToSerial_(common.tanggal_surat || common.tanggal_agenda);
    const tingkat = clean_(common.tingkat_perkembangan) || 'Asli';
    const kkTingkat = tingkat === 'Asli & Copy' ? 'Asli' : tingkat;
    const linkDisplay = clean_(common.link_display) || String(agendaNumber);
    const yearFields = common.year_fields && typeof common.year_fields === 'object'
      ? common.year_fields : {};
    const kkMaxCol = formatYear === 2027 ? 24 : 23;
    const n = items.length;

    const preparedItems = items.map(function (it, idx) {
      const serial = dateToSerial_(it.tanggal_surat || common.tanggal_surat || common.tanggal_agenda);
      const jumlah = Math.max(1, Number(it.jumlah) || 1);
      const noItem = Math.max(1, Number(it.no_item) || (idx + 1));
      return {
        index: idx,
        noItem: noItem,
        uraian: clean_(it.uraian || common.hal),
        serial: serial,
        tingkat: clean_(it.tingkat) || tingkat,
        jumlah: jumlah
      };
    });

    ensureRows_(kkSh, kkState.nextRow);
    ensureRows_(dibSh, dibState.nextRow + n - 1);
    snapKK = snapshotRows_(kkSh, kkState.nextRow, 1, kkMaxCol);
    snapDIB = snapshotRows_(dibSh, dibState.nextRow, n, CONFIG.DIB.MAX_COL);

    const kkRow = new Array(kkMaxCol).fill('');
    kkRow[CONFIG.KK.COL.A - 1] = agendaSerial;
    kkRow[CONFIG.KK.COL.B - 1] = agendaNumber;
    kkRow[CONFIG.KK.COL.C - 1] = kkSuratSerial;
    kkRow[CONFIG.KK.COL.D - 1] = clean_(common.asal_surat);
    kkRow[CONFIG.KK.COL.E - 1] = clean_(common.nomor_surat);
    kkRow[CONFIG.KK.COL.F - 1] = clean_(common.hal);
    kkRow[CONFIG.KK.COL.G - 1] = clean_(common.lampiran) || '-';
    if (formatYear === 2026) {
      kkRow[CONFIG.KK.COL.H - 1] = clean_(common.jenis_surat) || 'Disposisi';
    } else {
      const jenis = clean_(common.jenis_surat);
      kkRow[CONFIG.KK.COL.H - 1] =
        CONFIG.KK.JENIS_SURAT_2027.indexOf(jenis) !== -1 ? jenis : '';
    }
    kkRow[CONFIG.KK.COL.I - 1] = clean_(common.sifat) || 'Biasa';
    kkRow[CONFIG.KK.COL.K - 1] = kkTingkat;
    kkRow[CONFIG.KK.COL.L - 1] = clean_(common.kategori) || 'Intern';
    const yearValue = function (key, fallback) {
      return yearFields[key] === undefined || yearFields[key] === null
        ? fallback : yearFields[key];
    };
    kkRow[12] = dateToSerial_(yearValue('tanggal_disposisi', common.tanggal_agenda || common.tanggal_surat));
    if (formatYear === 2026) {
      kkRow[13] = clean_(common.nomor_surat_tugas);
      kkRow[14] = Boolean(common.digitalisasi);
      kkRow[15] = clean_(yearValue('link_digitalisasi', common.link_url || linkDisplay));
      kkRow[16] = Boolean(yearValue('arsip', false));
      kkRow[17] = clean_(yearValue('link_arsip', ''));
      kkRow[18] = clean_(yearValue('tamu', ''));
      kkRow[19] = dateToSerial_(yearValue('tanggal_pelaksanaan', ''));
      kkRow[20] = clean_(yearValue('waktu', ''));
      kkRow[21] = clean_(yearValue('tempat', ''));
      kkRow[22] = clean_(common.bentuk_surat) || 'Pdf';
    } else {
      kkRow[13] = clean_(yearValue('tujuan', ''));
      kkRow[14] = clean_(common.nomor_surat_tugas);
      kkRow[15] = Boolean(common.digitalisasi);
      kkRow[16] = clean_(yearValue('link_arsip', common.link_url || linkDisplay));
      kkRow[17] = clean_(yearValue('tamu', ''));
      kkRow[18] = dateToSerial_(yearValue('tanggal_pelaksanaan', ''));
      kkRow[19] = clean_(yearValue('waktu', ''));
      kkRow[20] = clean_(yearValue('tempat', ''));
      kkRow[21] = clean_(yearValue('status', ''));
      kkRow[22] = clean_(yearValue('metode', ''));
      kkRow[23] = clean_(common.bentuk_surat) || 'Pdf';
    }

    const dibRows = preparedItems.map(function (p) {
      const row = new Array(CONFIG.DIB.MAX_COL).fill('');
      row[CONFIG.DIB.COL.A - 1] = p.index === 0 ? noBerkas : '';
      row[CONFIG.DIB.COL.B - 1] = kode;
      row[CONFIG.DIB.COL.E - 1] = clean_(common.hal);
      row[CONFIG.DIB.COL.F - 1] = p.noItem;
      row[CONFIG.DIB.COL.G - 1] = p.uraian;
      row[CONFIG.DIB.COL.H - 1] = p.serial;
      row[CONFIG.DIB.COL.I - 1] = p.tingkat;
      row[CONFIG.DIB.COL.J - 1] = p.jumlah;
      row[CONFIG.DIB.COL.K - 1] = clean_(common.unit_pengolah) || 'Tata Usaha';
      row[CONFIG.DIB.COL.L - 1] = clean_(common.lokasi_simpan) || 'Drive Kesekretariatan';
      row[CONFIG.DIB.COL.Q - 1] = clean_(common.rak);
      row[CONFIG.DIB.COL.R - 1] = clean_(common.box);
      row[CONFIG.DIB.COL.S - 1] = clean_(common.folder);
      row[CONFIG.DIB.COL.T - 1] = clean_(common.keterangan);
      return row;
    });

    kkSh.getRange(kkState.nextRow, 1, 1, kkRow.length).setValues([kkRow]);
    dibSh.getRange(dibState.nextRow, 1, n, dibRows[0].length).setValues(dibRows);

    const kkEng = getFormulaEngine_(kkSh);
    const dibEng = getFormulaEngine_(dibSh);
    kkSh.getRange(kkState.nextRow, CONFIG.KK.COL.J, 1, 1)
      .setFormulas([[buildKkClassificationFormula_(kkState.nextRow, kkEng)]]);

    ['C', 'D', 'M', 'N', 'O', 'P'].forEach(function (letter) {
      const formulas = preparedItems.map(function (p) {
        return [buildDibFormulas_(dibState.nextRow + p.index, dibEng)[letter]];
      });
      dibSh.getRange(dibState.nextRow, CONFIG.DIB.COL[letter], n, 1).setFormulas(formulas);
    });

    copyRowFormats_(kkSh, kkState.lastPayloadRow, kkState.nextRow, 1, kkRow.length);
    copyRowFormats_(dibSh, dibState.lastPayloadRow, dibState.nextRow, n, CONFIG.DIB.MAX_COL);
    [1, 3, 13, formatYear === 2026 ? 20 : 19].forEach(function (c) {
      kkSh.getRange(kkState.nextRow, c, 1, 1).setNumberFormat(CONFIG.KK.DATE_FORMAT);
    });
    CONFIG.DIB.DATE_COLS.forEach(function (c) {
      dibSh.getRange(dibState.nextRow, c, n, 1).setNumberFormat(CONFIG.DIB.DATE_FORMAT);
    });
    setHyperlink_(kkSh, formatYear === 2026 ? 16 : 17, kkState.nextRow, linkDisplay, linkUrl);
    applyValidations_(kkSh, CONFIG.KK.VALIDATIONS, kkState.nextRow, 1, kkState.lastPayloadRow);
    applyValidations_(dibSh, CONFIG.DIB.VALIDATIONS, dibState.nextRow, n, dibState.lastPayloadRow);
    SpreadsheetApp.flush();

    const writtenDibRows = preparedItems.map(function (p) { return dibState.nextRow + p.index; });
    const response = {
      ok: true,
      requestId: requestId,
      agenda_number: agendaNumber,
      no_berkas: noBerkas,
      kkRow: kkState.nextRow,
      dibRows: writtenDibRows
    };
    storeRequestResult_(requestId, response);
    return response;
  } catch (err) {
    try { restoreRows_(snapDIB); } catch (ignore) {}
    try { restoreRows_(snapKK); } catch (ignore) {}
    throw err;
  } finally {
    lock.releaseLock();
  }
}
