import React, { useState, useEffect } from 'react';
import { X, Plus, Trash2, Upload } from 'lucide-react';
import { api } from '../api';

function isoToLocalInput(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function localInputToIso(localVal) {
  if (!localVal || !localVal.trim()) return '';
  const d = new Date(localVal);
  return Number.isNaN(d.getTime()) ? localVal : d.toISOString();
}

export default function AssignmentModal({ isOpen, onClose, onSaved, groups, editingAssignment, notify }) {
  const isEdit = Boolean(editingAssignment);

  const [groupTarget, setGroupTarget] = useState('all');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [allowedExtensions, setAllowedExtensions] = useState('.txt,.py,.html,.js,.csv,.json,.sql');
  const [checkType, setCheckType] = useState('exact_match');
  const [isActive, setIsActive] = useState(true);
  const [deadline, setDeadline] = useState('');

  // Exact match state
  const [referenceText, setReferenceText] = useState('');
  const [caseSensitive, setCaseSensitive] = useState(false);

  // Rule based state
  const [rules, setRules] = useState([{ type: 'contains', value: '', case_sensitive: false }]);

  // Document check state
  const [excelCells, setExcelCells] = useState([{ coord: 'B2', expected: '' }]);
  const [excelReqValues, setExcelReqValues] = useState('');
  const [excelReqFormulas, setExcelReqFormulas] = useState('');
  const [docxBlocksText, setDocxBlocksText] = useState('');
  const [minBlocksMatch, setMinBlocksMatch] = useState('');
  const [minSlides, setMinSlides] = useState('');

  // Media check state
  const [minWidth, setMinWidth] = useState('200');
  const [minHeight, setMinHeight] = useState('150');
  const [requiredUrlContains, setRequiredUrlContains] = useState('');

  // Optional uploaded files
  const [referenceFile, setReferenceFile] = useState(null);
  const [sampleFile, setSampleFile] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !saving) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, saving, onClose]);

  useEffect(() => {
    if (!isOpen) return;
    if (editingAssignment) {
      setGroupTarget(String(editingAssignment.group_id));
      setTitle(editingAssignment.title || '');
      setDescription(editingAssignment.description || '');
      setAllowedExtensions(editingAssignment.allowed_extensions || '.txt');
      setCheckType(editingAssignment.check_type || 'exact_match');
      setIsActive(Boolean(editingAssignment.is_active));
      setDeadline(isoToLocalInput(editingAssignment.deadline));

      const ref = editingAssignment.reference_data || {};
      setReferenceText(ref.reference_text || '');
      setCaseSensitive(Boolean(ref.case_sensitive));

      if (Array.isArray(ref.rules) && ref.rules.length > 0) {
        setRules(
          ref.rules.map((r) =>
            typeof r === 'string'
              ? { type: r.startsWith('regex:') ? 'regex' : 'contains', value: r.replace(/^regex:/, ''), case_sensitive: false }
              : { type: r.type || 'contains', value: r.value || '', case_sensitive: Boolean(r.case_sensitive) }
          )
        );
      } else {
        setRules([{ type: 'contains', value: '', case_sensitive: false }]);
      }

      if (ref.excel_cells && typeof ref.excel_cells === 'object' && Object.keys(ref.excel_cells).length > 0) {
        setExcelCells(
          Object.entries(ref.excel_cells).map(([coord, expected]) => ({
            coord,
            expected: String(expected),
          }))
        );
      } else {
        setExcelCells([{ coord: 'B2', expected: '' }]);
      }

      setExcelReqValues(Array.isArray(ref.excel_required_values) ? ref.excel_required_values.join(', ') : '');
      setExcelReqFormulas(Array.isArray(ref.excel_required_formulas) ? ref.excel_required_formulas.join(', ') : '');
      setDocxBlocksText(Array.isArray(ref.docx_blocks) ? ref.docx_blocks.join('\n') : '');
      setMinBlocksMatch(ref.min_blocks_match != null ? String(ref.min_blocks_match) : '');
      setMinSlides(ref.min_slides != null ? String(ref.min_slides) : '');
      setMinWidth(ref.min_width != null ? String(ref.min_width) : '200');
      setMinHeight(ref.min_height != null ? String(ref.min_height) : '150');
      setRequiredUrlContains(ref.required_url_contains || '');
    } else {
      setGroupTarget(groups.length > 0 ? 'all' : '');
      setTitle('');
      setDescription('');
      setAllowedExtensions('.txt,.py,.html,.js,.csv,.json,.sql');
      setCheckType('exact_match');
      setIsActive(true);
      setDeadline('');
      setReferenceText('');
      setCaseSensitive(false);
      setRules([{ type: 'contains', value: '', case_sensitive: false }]);
      setExcelCells([{ coord: 'B2', expected: '' }]);
      setExcelReqValues('');
      setExcelReqFormulas('');
      setDocxBlocksText('');
      setMinBlocksMatch('');
      setMinSlides('');
      setMinWidth('200');
      setMinHeight('150');
      setRequiredUrlContains('');
    }
    setReferenceFile(null);
    setSampleFile(null);
  }, [isOpen, editingAssignment, groups]);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) {
      notify('Topshiriq nomini kiriting.', 'error');
      return;
    }

    // Preserve any existing metadata keys if editing with the same check_type
    const refData =
      isEdit && editingAssignment?.check_type === checkType && editingAssignment?.reference_data
        ? { ...editingAssignment.reference_data }
        : {};

    if (checkType === 'exact_match') {
      refData.reference_text = referenceText;
      refData.case_sensitive = caseSensitive;
    } else if (checkType === 'rule_based') {
      refData.rules = rules.filter((r) => r.value.trim() !== '');
    } else if (checkType === 'document_check') {
      const cellsObj = {};
      excelCells.forEach((c) => {
        if (c.coord.trim() && c.expected.trim() !== '') {
          cellsObj[c.coord.trim()] = c.expected.trim();
        }
      });
      if (Object.keys(cellsObj).length > 0) {
        refData.excel_cells = cellsObj;
      } else {
        delete refData.excel_cells;
      }

      const reqVals = excelReqValues
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      if (reqVals.length > 0) refData.excel_required_values = reqVals;
      else delete refData.excel_required_values;

      const reqFrms = excelReqFormulas
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      if (reqFrms.length > 0) refData.excel_required_formulas = reqFrms;
      else delete refData.excel_required_formulas;

      const blocks = docxBlocksText
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
      if (blocks.length > 0) {
        refData.docx_blocks = blocks;
      } else {
        delete refData.docx_blocks;
      }

      if (minBlocksMatch && Number(minBlocksMatch) > 0) {
        refData.min_blocks_match = Number(minBlocksMatch);
      } else {
        delete refData.min_blocks_match;
      }

      if (minSlides && Number(minSlides) > 0) {
        refData.min_slides = Number(minSlides);
      } else {
        delete refData.min_slides;
      }
    } else if (checkType === 'media_check') {
      if (minWidth && Number(minWidth) > 0) refData.min_width = Number(minWidth);
      if (minHeight && Number(minHeight) > 0) refData.min_height = Number(minHeight);
      if (minSlides && Number(minSlides) > 0) refData.min_slides = Number(minSlides);
      else delete refData.min_slides;
      if (requiredUrlContains.trim()) refData.required_url_contains = requiredUrlContains.trim();
      else delete refData.required_url_contains;
    }

    const formData = new FormData();
    if (isEdit) {
      formData.append('group_id', groupTarget);
    } else {
      formData.append('group_target', groupTarget);
    }
    formData.append('title', title.trim());
    formData.append('description', description.trim());
    formData.append('allowed_extensions', allowedExtensions.trim());
    formData.append('check_type', checkType);
    formData.append('reference_data', JSON.stringify(refData));
    formData.append('is_active', String(isActive));
    formData.append('deadline', localInputToIso(deadline));

    if (referenceFile) formData.append('reference_file', referenceFile);
    if (sampleFile) formData.append('sample_file', sampleFile);

    setSaving(true);
    try {
      if (isEdit) {
        await api.updateAssignment(editingAssignment.id, formData);
        notify('Topshiriq muvaffaqiyatli yangilandi.', 'success');
      } else {
        await api.createAssignment(formData);
        notify('Yangi topshiriq muvaffaqiyatli yaratildi.', 'success');
      }
      onSaved();
      onClose();
    } catch (err) {
      notify(err.message || 'Saqlashda xatolik yuz berdi.', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/30 backdrop-blur-sm overflow-y-auto"
      onClick={() => { if (!saving) onClose(); }}
    >
      <div
        className="glass-panel-strong w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 sm:p-7 animate-fade-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-lg font-bold text-slate-900">
            {isEdit ? 'Topshiriqni tahrirlash' : 'Yangi topshiriq qo‘shish'}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="w-9 h-9 rounded-xl btn-glass flex items-center justify-center text-slate-500 hover:text-slate-900 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Guruh
              </label>
              <select
                value={groupTarget}
                onChange={(e) => setGroupTarget(e.target.value)}
                className="w-full px-3.5 py-2.5 text-sm glass-input cursor-pointer"
              >
                {!isEdit && <option value="all">Barcha guruhlarga</option>}
                {groups.map((g) => (
                  <option key={g.id} value={String(g.id)}>
                    {g.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Tekshirish usuli
              </label>
              <select
                value={checkType}
                onChange={(e) => {
                  const val = e.target.value;
                  setCheckType(val);
                  if (val === 'document_check' && !isEdit) {
                    setAllowedExtensions('.xlsx,.docx');
                  }
                }}
                className="w-full px-3.5 py-2.5 text-sm glass-input cursor-pointer"
              >
                <option value="exact_match">Aniq moslik (Exact / Normalized)</option>
                <option value="rule_based">Kalit so‘zlar / RegEx qoidalari</option>
                <option value="document_check">Jadval / Hujjat / Taqdimot (.xlsx, .docx, .pptx)</option>
                <option value="media_check">Rasm / PDF / Canva / Access (Unikallik tekshiruvi bilan)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
              Topshiriq sarlavhasi
            </label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Masalan: 4-topshiriq: SQL so‘rovlar"
              className="w-full px-3.5 py-2.5 text-sm glass-input"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
              Shart va tavsif
            </label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Talaba bajarishi kerak bo‘lgan vazifa tafsilotlari..."
              className="w-full px-3.5 py-2.5 text-sm glass-input resize-none"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Ruxsat etilgan fayl formatlari
              </label>
              <input
                type="text"
                value={allowedExtensions}
                onChange={(e) => setAllowedExtensions(e.target.value)}
                placeholder=".txt,.py,.html,.xlsx,.jpg,.png"
                className="w-full px-3.5 py-2.5 text-sm glass-input"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Yakuniy muddat / Deadline (ixtiyoriy)
              </label>
              <input
                type="datetime-local"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                className="w-full px-3.5 py-2.5 text-sm glass-input"
              />
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <input
              id="assign-active"
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
              className="w-4 h-4 rounded accent-indigo-600 cursor-pointer"
            />
            <label htmlFor="assign-active" className="text-sm font-medium text-slate-700 cursor-pointer">
              Topshiriq faol (talabalarga ko‘rinadi)
            </label>
          </div>

          {/* Dynamic Verification Criteria Section */}
          <div className="p-4 rounded-2xl bg-indigo-500/[0.04] border border-indigo-200/60 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-700">
              Tekshirish mezoni (Etalon)
            </h3>

            {checkType === 'exact_match' && (
              <>
                <textarea
                  rows={4}
                  value={referenceText}
                  onChange={(e) => setReferenceText(e.target.value)}
                  placeholder="Etalon matnni shu yerga kiriting (yoki pastdan etalon fayl yuklang)..."
                  className="w-full px-3.5 py-2.5 text-sm glass-input font-mono"
                />
                <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={caseSensitive}
                    onChange={(e) => setCaseSensitive(e.target.checked)}
                    className="accent-indigo-600"
                  />
                  Katta-kichik harflarni farqlash (case-sensitive)
                </label>
              </>
            )}

            {checkType === 'rule_based' && (
              <div className="space-y-2.5">
                {rules.map((rule, idx) => (
                  <div key={idx} className="flex flex-wrap sm:flex-nowrap items-center gap-2">
                    <select
                      value={rule.type}
                      onChange={(e) => {
                        const next = [...rules];
                        next[idx].type = e.target.value;
                        setRules(next);
                      }}
                      className="px-2.5 py-2 text-xs glass-input cursor-pointer"
                    >
                      <option value="contains">Kalit so‘z</option>
                      <option value="regex">RegEx</option>
                    </select>
                    <input
                      type="text"
                      value={rule.value}
                      onChange={(e) => {
                        const next = [...rules];
                        next[idx].value = e.target.value;
                        setRules(next);
                      }}
                      placeholder={rule.type === 'regex' ? 'Masalan: <h1[^>]*>.*</h1>' : 'Masalan: SELECT * FROM'}
                      className="flex-1 px-3 py-2 text-xs glass-input font-mono"
                    />
                    <button
                      type="button"
                      onClick={() => setRules(rules.filter((_, i) => i !== idx))}
                      className="p-2 rounded-xl text-red-500 hover:bg-red-500/10 cursor-pointer"
                      disabled={rules.length === 1}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => setRules([...rules, { type: 'contains', value: '', case_sensitive: false }])}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Yana qoida qo‘shish
                </button>
              </div>
            )}

            {checkType === 'document_check' && (
              <div className="space-y-4">
                <div>
                  <div className="text-xs font-semibold text-slate-600 mb-2">
                    Excel (.xlsx) katak qiymatlari / formulalari:
                  </div>
                  <div className="space-y-2">
                    {excelCells.map((cell, idx) => (
                      <div key={idx} className="flex items-center gap-2">
                        <input
                          type="text"
                          value={cell.coord}
                          onChange={(e) => {
                            const next = [...excelCells];
                            next[idx].coord = e.target.value;
                            setExcelCells(next);
                          }}
                          placeholder="B2 yoki Sheet1!B2"
                          className="w-36 px-3 py-2 text-xs glass-input font-mono"
                        />
                        <input
                          type="text"
                          value={cell.expected}
                          onChange={(e) => {
                            const next = [...excelCells];
                            next[idx].expected = e.target.value;
                            setExcelCells(next);
                          }}
                          placeholder="Kutilgan qiymat (masalan: 150 yoki =SUM(A1:A5))"
                          className="flex-1 px-3 py-2 text-xs glass-input font-mono"
                        />
                        <button
                          type="button"
                          onClick={() => setExcelCells(excelCells.filter((_, i) => i !== idx))}
                          className="p-2 rounded-xl text-red-500 hover:bg-red-500/10 cursor-pointer"
                          disabled={excelCells.length === 1}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                    <button
                      type="button"
                      onClick={() => setExcelCells([...excelCells, { coord: '', expected: '' }])}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Katak qo‘shish
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <div className="text-xs font-semibold text-slate-600 mb-1.5">
                      Excel majburiy qiymatlar (vergul bilan):
                    </div>
                    <input
                      type="text"
                      value={excelReqValues}
                      onChange={(e) => setExcelReqValues(e.target.value)}
                      placeholder="253, 233, 270"
                      className="w-full px-3 py-2 text-xs glass-input font-mono"
                    />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-slate-600 mb-1.5">
                      Excel majburiy formulalar (vergul bilan):
                    </div>
                    <input
                      type="text"
                      value={excelReqFormulas}
                      onChange={(e) => setExcelReqFormulas(e.target.value)}
                      placeholder="SUM, AVERAGE"
                      className="w-full px-3 py-2 text-xs glass-input font-mono"
                    />
                  </div>
                </div>

                <div>
                  <div className="text-xs font-semibold text-slate-600 mb-1.5">
                    Word (.docx) majburiy matn bloklari (har bir qatorda bittadan):
                  </div>
                  <textarea
                    rows={3}
                    value={docxBlocksText}
                    onChange={(e) => setDocxBlocksText(e.target.value)}
                    placeholder={"Kirish\nAsosiy qism\nXulosa"}
                    className="w-full px-3 py-2 text-xs glass-input"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <div className="text-xs font-semibold text-slate-600 mb-1.5">
                      Word min. mos keluvchi bloklar soni:
                    </div>
                    <input
                      type="number"
                      min="1"
                      value={minBlocksMatch}
                      onChange={(e) => setMinBlocksMatch(e.target.value)}
                      placeholder="Hammasi"
                      className="w-full px-3 py-2 text-xs glass-input"
                    />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-slate-600 mb-1.5">
                      PowerPoint (.pptx) min. slaydlar soni:
                    </div>
                    <input
                      type="number"
                      min="1"
                      value={minSlides}
                      onChange={(e) => setMinSlides(e.target.value)}
                      placeholder="Masalan: 5"
                      className="w-full px-3 py-2 text-xs glass-input"
                    />
                  </div>
                </div>
              </div>
            )}

            {checkType === 'media_check' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <div className="text-xs font-semibold text-slate-600 mb-1.5">
                    Rasm min. kengligi (px):
                  </div>
                  <input
                    type="number"
                    min="50"
                    value={minWidth}
                    onChange={(e) => setMinWidth(e.target.value)}
                    className="w-full px-3 py-2 text-xs glass-input"
                  />
                </div>
                <div>
                  <div className="text-xs font-semibold text-slate-600 mb-1.5">
                    Rasm min. balandligi (px):
                  </div>
                  <input
                    type="number"
                    min="50"
                    value={minHeight}
                    onChange={(e) => setMinHeight(e.target.value)}
                    className="w-full px-3 py-2 text-xs glass-input"
                  />
                </div>
                <div>
                  <div className="text-xs font-semibold text-slate-600 mb-1.5">
                    PPTX min. slaydlar soni (ixtiyoriy):
                  </div>
                  <input
                    type="number"
                    min="1"
                    value={minSlides}
                    onChange={(e) => setMinSlides(e.target.value)}
                    placeholder="3"
                    className="w-full px-3 py-2 text-xs glass-input"
                  />
                </div>
                <div>
                  <div className="text-xs font-semibold text-slate-600 mb-1.5">
                    Havola (.txt) kalit qismi (ixtiyoriy):
                  </div>
                  <input
                    type="text"
                    value={requiredUrlContains}
                    onChange={(e) => setRequiredUrlContains(e.target.value)}
                    placeholder="forms.gle|docs.google.com/forms"
                    className="w-full px-3 py-2 text-xs glass-input font-mono"
                  />
                </div>
              </div>
            )}

            {/* Optional Reference File */}
            {(checkType === 'exact_match' || checkType === 'document_check') && (
              <div className="pt-2 border-t border-indigo-200/50">
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">
                  Yoki etalon fayl yuklash (ixtiyoriy):
                </label>
                <label className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl btn-glass text-xs font-medium cursor-pointer">
                  <Upload className="w-3.5 h-3.5 text-indigo-600" />
                  <span>
                    {referenceFile
                      ? referenceFile.name
                      : editingAssignment?.reference_data?.reference_filename
                      ? `Mavjud: ${editingAssignment.reference_data.reference_filename}`
                      : 'Etalon fayl tanlash'}
                  </span>
                  <input
                    type="file"
                    className="hidden"
                    onChange={(e) => setReferenceFile(e.target.files?.[0] || null)}
                  />
                </label>
              </div>
            )}
          </div>

          {/* Optional Sample File for students */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
              Talabalar uchun namunaviy fayl (ixtiyoriy)
            </label>
            <label className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl btn-glass text-xs font-medium cursor-pointer">
              <Upload className="w-3.5 h-3.5 text-indigo-600" />
              <span>
                {sampleFile
                  ? sampleFile.name
                  : editingAssignment?.sample_filename
                  ? `Mavjud: ${editingAssignment.sample_filename}`
                  : 'Namuna fayl yuklash'}
              </span>
              <input
                type="file"
                className="hidden"
                onChange={(e) => setSampleFile(e.target.files?.[0] || null)}
              />
            </label>
          </div>

          <div className="flex justify-end gap-3 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2.5 text-sm font-semibold btn-glass cursor-pointer"
            >
              Bekor qilish
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2.5 text-sm font-semibold btn-primary cursor-pointer"
            >
              {saving ? 'Saqlanmoqda...' : isEdit ? 'O‘zgarishlarni saqlash' : 'Topshiriqni yaratish'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
