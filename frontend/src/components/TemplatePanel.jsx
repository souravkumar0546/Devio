/**
 * Pixel-perfect replica of FORM-GMP-QA-0504.
 * Every field is editable inline. Section 1 has clickable checkboxes.
 */

import EditableField from './EditableField';
import { getReportDownloadUrl } from '../lib/api';

/* ── helpers ── */
function Cell({ children, className = '', header }) {
  const base = 'border border-gray-400 px-2 py-1.5 text-left align-top';
  const bg = header ? 'bg-gray-50 font-semibold' : '';
  return <td className={`${base} ${bg} ${className}`}>{children}</td>;
}

function ECell({ fieldId, v, s, onChange, placeholder, multiline, className = '' }) {
  return (
    <td className={`border border-gray-400 px-0 py-0 align-top ${className}`}>
      <EditableField
        value={v(fieldId)}
        status={s(fieldId)}
        placeholder={placeholder}
        onChange={(val) => onChange(fieldId, val)}
        multiline={multiline}
      />
    </td>
  );
}

/* ── Source row checkbox ── */
function SourceRow({ label, sourceType, category, docRef, selected, onSelect, onChange, v, s }) {
  return (
    <tr>
      <td className="border border-gray-400 px-2 py-1.5">
        <label className="flex items-center gap-2 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={selected}
            onChange={() => onSelect(label)}
            className="w-3.5 h-3.5 accent-green-600 cursor-pointer"
          />
          <span className={selected ? 'text-gray-900 font-medium' : 'text-gray-600'}>{label}</span>
        </label>
      </td>
      <td className="border border-gray-400 px-0 py-0 align-top">
        {selected ? (
          <EditableField
            value={v('source_category')}
            status={s('source_category')}
            placeholder="Critical / Major / Minor"
            onChange={(val) => onChange('source_category', val)}
          />
        ) : <div className="px-2 py-1.5">&nbsp;</div>}
      </td>
      <td className="border border-gray-400 px-0 py-0 align-top">
        {selected ? (
          <EditableField
            value={v('document_ref_number')}
            status={s('document_ref_number')}
            placeholder="PR# ..."
            onChange={(val) => onChange('document_ref_number', val)}
          />
        ) : <div className="px-2 py-1.5">&nbsp;</div>}
      </td>
    </tr>
  );
}

/* ── main component ── */
export default function TemplatePanel({ fields, coverage, sessionId, onFieldChange }) {
  const v = (id) => fields?.[id]?.value || '';
  const s = (id) => coverage?.[id] || 'empty';
  const onChange = onFieldChange || (() => {});

  const selectedSource = v('source_type');
  const handleSelectSource = (label) => {
    onChange('source_type', label);
  };

  const SOURCES = ['Deviation', 'OOS', 'OOT', 'Customer Complaint', 'Any other'];

  return (
    <div className="flex flex-col h-full">
      {/* Tab bar */}
      <div className="px-4 py-2 border-b border-gray-200 bg-white flex items-center justify-between shrink-0">
        <span className="text-[11px] font-semibold text-gray-500 uppercase tracking-wide">FORM-GMP-QA-0504 &mdash; Live</span>
        {sessionId && (
          <a href={getReportDownloadUrl(sessionId)} download
            className="text-[10px] px-2.5 py-1 rounded bg-gray-900 text-white hover:bg-gray-800">
            Download .docx
          </a>
        )}
      </div>

      {/* Document scroll */}
      <div className="flex-1 overflow-y-auto bg-gray-100">
        <div className="max-w-[640px] mx-auto my-4 bg-white shadow-sm border border-gray-200 text-[11px] leading-[1.5] text-gray-700">

          {/* ═══ PAGE 1: HEADER ═══ */}
          <div className="p-8">
            <table className="w-full border-collapse border border-gray-400 mb-0">
              <tbody>
                <tr>
                  <Cell className="w-[40%] font-bold italic text-sm text-blue-900">Syngene</Cell>
                  <Cell className="w-[30%] text-center font-semibold">Template</Cell>
                  <Cell className="w-[30%]"><b>Department:</b><br/>Quality Assurance</Cell>
                </tr>
                <tr><td colSpan={3} className="border border-gray-400 px-2 py-1.5 font-semibold">Reference SOP No.: SOP-GMP-QA-0066</td></tr>
                <tr><td colSpan={3} className="border border-gray-400 px-2 py-1.5 font-semibold">Title: ANNEXURE 02 - TEMPLATE FOR INVESTIGATION REPORT</td></tr>
                <tr>
                  <Cell>Document No:<br/><b>FORM-GMP-QA-0504</b></Cell>
                  <Cell>Version No.:<br/><b>3.0</b></Cell>
                  <Cell>Effective date:<br/><b>04-Jul-2024</b></Cell>
                </tr>
              </tbody>
            </table>

            <div className="mt-16 mb-4 text-center">
              <h1 className="text-lg font-bold text-gray-900 mb-6">INVESTIGATION REPORT</h1>
              <div className="text-left max-w-md mx-auto">
                <div className="flex items-start gap-1 mb-2">
                  <span className="font-semibold shrink-0">DOCUMENT REFERENCE NO.:</span>
                  <div className="flex-1">
                    <EditableField value={v('document_ref_number')} status={s('document_ref_number')}
                      placeholder="<<E.g., Deviation, OOS, OOT, Customer complaint, DI, etc.>>"
                      onChange={(val) => onChange('document_ref_number', val)} />
                  </div>
                </div>
                <div className="flex items-start gap-1">
                  <span className="font-semibold shrink-0">DATE OF INITIATION:</span>
                  <div className="flex-1">
                    <EditableField value={v('date_of_initiation')} status={s('date_of_initiation')}
                      placeholder="<<Insert date of initiation>>"
                      onChange={(val) => onChange('date_of_initiation', val)} />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <hr className="border-dashed border-gray-300 mx-4" />

          {/* ═══ SECTION 1: SOURCE ═══ */}
          <div className="p-8">
            <h2 className="font-bold text-xs text-gray-900 mb-3">1. SOURCE OF NON-CONFORMITY/UNEXPECTED OUTCOME</h2>
            <table className="w-full border-collapse border border-gray-400 mb-6">
              <thead>
                <tr>
                  <Cell header className="w-[40%]">Source of Non-Conformity</Cell>
                  <Cell header className="w-[30%] text-center">Category of Non-Conformity<br/>(Critical / Major / Minor)</Cell>
                  <Cell header className="w-[30%] text-center">Document Reference<br/>Number</Cell>
                </tr>
              </thead>
              <tbody>
                {SOURCES.map(src => (
                  <SourceRow
                    key={src}
                    label={src}
                    selected={selectedSource.toLowerCase() === src.toLowerCase()}
                    onSelect={handleSelectSource}
                    onChange={onChange}
                    v={v} s={s}
                  />
                ))}
              </tbody>
            </table>

            {/* ═══ SECTION 2: DESCRIPTION ═══ */}
            <h2 className="font-bold text-xs text-gray-900 mb-2">2. DESCRIPTION OF THE NON-CONFORMITY/ UNEXPECTED OUTCOME</h2>
            <p className="mb-1 ml-4">2.1. Description:</p>
            <div className="ml-4 mb-3">
              <EditableField value={v('description')} status={s('description')} multiline
                placeholder="Describe the non-conformity..." onChange={(val) => onChange('description', val)} />
            </div>

            <p className="mb-1 ml-4">2.2. Reference Documents/Instruments/Equipment/Products/Others:</p>
            <div className="ml-4 mb-3">
              <EditableField value={v('reference_docs')} status={s('reference_docs')}
                placeholder="SOP references, equipment IDs..." onChange={(val) => onChange('reference_docs', val)} />
            </div>

            <p className="mb-1 ml-4">2.3. Initiator Name and Department:</p>
            <div className="ml-4 mb-6">
              <EditableField value={v('initiator')} status={s('initiator')}
                placeholder="Name, Employee ID, Department" onChange={(val) => onChange('initiator', val)} />
            </div>

            {/* ═══ SECTION 3: PRE-EVALUATION ═══ */}
            <h2 className="font-bold text-xs text-gray-900 mb-2">3. PRE-EVALUATION OF THE NON-CONFORMITY/UNEXPECTED OUTCOME:</h2>
            <p className="mb-1 ml-4">3.1. Initial/Preliminary Impact assessment:</p>
            <div className="ml-4 mb-3">
              <EditableField value={v('preliminary_impact')} status={s('preliminary_impact')} multiline
                placeholder="" onChange={(val) => onChange('preliminary_impact', val)} />
            </div>
            <p className="mb-1 ml-4">3.2. Immediate Actions or Correction:</p>
            <div className="ml-4 mb-6">
              <EditableField value={v('immediate_actions')} status={s('immediate_actions')} multiline
                placeholder="" onChange={(val) => onChange('immediate_actions', val)} />
            </div>

            {/* ═══ SECTION 4: HISTORICAL CHECK ═══ */}
            <h2 className="font-bold text-xs text-gray-900 mb-2">4. HISTORICAL CHECK:</h2>
            <table className="w-full border-collapse border border-gray-400 mb-6">
              <tbody>
                {[
                  ['Reference of relevant data source reviewed for historical check', 'historical_data_source'],
                  ['Time frame of review', 'historical_timeframe'],
                  ['Justification for selection of less than 12 months time period, if applicable.', 'historical_justification'],
                  ['Similar in nature (Earlier PR numbers)', 'historical_similar_events'],
                ].map(([label, fid]) => (
                  <tr key={fid}>
                    <Cell header className="w-1/2">{label}</Cell>
                    <ECell fieldId={fid} v={v} s={s} onChange={onChange} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <hr className="border-dashed border-gray-300 mx-4" />

          {/* ═══ SECTION 5: INVESTIGATION ═══ */}
          <div className="p-8">
            <h2 className="font-bold text-xs text-gray-900 mb-3">5. INVESTIGATION:</h2>

            {/* 5.1 Team */}
            <p className="mb-2 ml-2">5.1 Investigation team (Not mandatory for minor deviation investigations):</p>
            <table className="w-full border-collapse border border-gray-400 mb-4">
              <thead><tr>
                <Cell header>Name</Cell><Cell header>Employee ID</Cell><Cell header>Designation</Cell><Cell header>Department</Cell>
              </tr></thead>
              <tbody><tr>
                <td colSpan={4} className="border border-gray-400 p-0">
                  <EditableField value={v('investigation_team')} status={s('investigation_team')} multiline
                    placeholder="Name | Emp ID | Designation | Department" onChange={(val) => onChange('investigation_team', val)} />
                </td>
              </tr></tbody>
            </table>

            {/* 5.2 Sequence */}
            <p className="mb-2 ml-2">5.2 Sequence of events (Not mandatory for minor deviation investigations):</p>
            <table className="w-full border-collapse border border-gray-400 mb-4">
              <thead><tr>
                <Cell header className="w-[20%]">Date</Cell><Cell header className="w-[15%]">Time</Cell><Cell header>Event</Cell>
              </tr></thead>
              <tbody><tr>
                <td colSpan={3} className="border border-gray-400 p-0">
                  <EditableField value={v('sequence_of_events')} status={s('sequence_of_events')} multiline
                    placeholder="" onChange={(val) => onChange('sequence_of_events', val)} />
                </td>
              </tr></tbody>
            </table>

            {/* 5.3 RCA */}
            <p className="mb-1 ml-2 font-semibold">5.3 Root Cause Analysis (Using investigation tools):</p>
            <p className="mb-3 ml-2 text-[10px] italic">(Note: Investigation must be concluded with highest probable root cause as minimum).</p>

            {/* 5.3.1 GEMBA */}
            <p className="mb-2 ml-4 font-semibold">5.3.1 GEMBA WALK (if applicable):</p>
            <table className="w-full border-collapse border border-gray-400 mb-4">
              <tbody>
                {['GEMBA WALK-Date and Time', 'Location', 'List of personnel', 'Findings', 'Inference'].map(lbl => (
                  <tr key={lbl}>
                    <Cell header className="w-[40%]">{lbl}</Cell>
                    <td className="border border-gray-400 p-0">
                      <EditableField value="" placeholder="" onChange={() => {}} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* 5.3.2 Process mapping */}
            <p className="mb-2 ml-4 font-semibold">5.3.2 PROCESS MAPPING AND GAP ANALYSIS (if applicable):</p>
            <table className="w-full border-collapse border border-gray-400 mb-4">
              <thead><tr>
                <Cell header className="w-1/2">What should happen as per procedure</Cell>
                <Cell header>What happened</Cell>
              </tr></thead>
              <tbody><tr>
                <td colSpan={2} className="border border-gray-400 p-0">
                  <EditableField value={v('process_mapping')} status={s('process_mapping')} multiline
                    placeholder="" onChange={(val) => onChange('process_mapping', val)} />
                </td>
              </tr></tbody>
            </table>

            {/* 5.3.3 Brainstorming */}
            <p className="mb-2 ml-4 font-semibold">5.3.3 BRAINSTORMING (if applicable):</p>
            <table className="w-full border-collapse border border-gray-400 mb-4">
              <tbody>
                {['Date and Time of Brainstorm', 'List of personnel involved', 'Problem Statement', 'Possible factors identified during brainstorm', 'Inference'].map(lbl => (
                  <tr key={lbl}>
                    <Cell header className="w-[45%]">{lbl}</Cell>
                    <td className="border border-gray-400 p-0">
                      <EditableField value="" placeholder="" onChange={() => {}} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {/* 5.3.4 Fishbone 6M */}
            <p className="mb-2 ml-4 font-semibold">5.3.4 Fish bone analysis (if applicable)- Prepare and furnish Cause and Effect Analysis diagram as per FORM-GMP-QA-0505.</p>
            <table className="w-full border-collapse border border-gray-400 mb-0">
              <tbody>
                <tr>
                  <td className="border border-gray-400 px-2 py-1.5 w-1/2"><b>Man:</b><br/><EditableField value="" placeholder="&#8226;" onChange={() => {}} /></td>
                  <td className="border border-gray-400 px-2 py-1.5"><b>Machine:</b><br/><EditableField value="" placeholder="&#8226;" onChange={() => {}} /></td>
                </tr>
                <tr>
                  <td className="border border-gray-400 px-2 py-1.5"><b>Material:</b><br/><EditableField value="" placeholder="&#8226;" onChange={() => {}} /></td>
                  <td className="border border-gray-400 px-2 py-1.5"><b>Measurement:</b><br/><EditableField value="" placeholder="&#8226;" onChange={() => {}} /></td>
                </tr>
                <tr>
                  <td className="border border-gray-400 px-2 py-1.5"><b>Method:</b><br/><EditableField value="" placeholder="&#8226;" onChange={() => {}} /></td>
                  <td className="border border-gray-400 px-2 py-1.5"><b>Mother Nature:</b><br/><EditableField value="" placeholder="&#8226;" onChange={() => {}} /></td>
                </tr>
              </tbody>
            </table>
            <div className="border border-gray-400 border-t-0 px-2 py-1 mb-4">
              <b>Inference-</b>
              <EditableField value={v('fishbone')} status={s('fishbone')} placeholder="" onChange={(val) => onChange('fishbone', val)} />
            </div>

            {/* 5.3.5 Fault Tree */}
            <p className="mb-2 ml-4 font-semibold">5.3.5 Fault Tree Analysis (if applicable)- Prepare and furnish Fault Tree Analysis diagram as per FORM-GMP-QA-0508.</p>
            <div className="ml-4 mb-4">
              <EditableField value={v('fault_tree')} status={s('fault_tree')} multiline placeholder="" onChange={(val) => onChange('fault_tree', val)} />
            </div>

            {/* 5.3.6 Pareto */}
            <p className="mb-2 ml-4 font-semibold">5.3.6 Pareto Analysis (if applicable)- Prepare and furnish Pareto Analysis chart as per FORM-GMP-QA-0506.</p>
            <div className="ml-4 mb-4">
              <EditableField value={v('pareto')} status={s('pareto')} multiline placeholder="" onChange={(val) => onChange('pareto', val)} />
            </div>

            {/* 5.3.7 5-WHY */}
            <p className="mb-2 ml-4 font-semibold">5.3.7 5-WHY Analysis (if applicable).</p>
            <table className="w-full border-collapse border border-gray-400 mb-4">
              <tbody>
                <tr><td colSpan={2} className="border border-gray-400 px-2 py-1.5 font-semibold">Problem Statement:</td></tr>
                {['Why1', 'Why 2', 'Why 3', 'Why 4', 'Why 5'].map(lbl => (
                  <tr key={lbl}>
                    <Cell header className="w-[15%]">{lbl}</Cell>
                    <td className="border border-gray-400 p-0">
                      <EditableField value="" placeholder="" onChange={() => {}} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="mb-4">
              <b>Inference:</b>
              <EditableField value={v('five_why')} status={s('five_why')} multiline placeholder="" onChange={(val) => onChange('five_why', val)} />
            </div>

            {/* 5.4 */}
            <p className="mb-1 ml-2 font-semibold">5.4 Summary of data and documents reviewed, and experiments done (If any):</p>
            <div className="ml-2 mb-4">
              <EditableField value={v('data_summary')} status={s('data_summary')} multiline placeholder="" onChange={(val) => onChange('data_summary', val)} />
            </div>

            {/* 5.5 */}
            <p className="mb-1 ml-2 font-semibold">5.5 Evaluation of root cause with historical check findings (If current root cause is similar in nature, evaluation to be performed as below).</p>
            <table className="w-full border-collapse border border-gray-400 mb-1">
              <thead><tr><Cell header>PR Number</Cell><Cell header>Root cause</Cell><Cell header>CAPA</Cell></tr></thead>
              <tbody><tr>
                <td colSpan={3} className="border border-gray-400 p-0">
                  <EditableField value={v('historical_root_cause_eval')} status={s('historical_root_cause_eval')} multiline
                    placeholder="" onChange={(val) => onChange('historical_root_cause_eval', val)} />
                </td>
              </tr></tbody>
            </table>
            <div className="border border-gray-400 border-t-0 px-2 py-1 mb-4"><b>Inference:</b></div>

            {/* 5.6 */}
            <p className="mb-1 ml-2 font-semibold">5.6 List of root causes and contributing factors:</p>
            <table className="w-full border-collapse border border-gray-400 mb-6">
              <thead><tr>
                <Cell header className="w-[45%]">Type (Definitive root cause/ Most Probable root cause / Contributing factor)</Cell>
                <Cell header>Cause description</Cell>
              </tr></thead>
              <tbody><tr>
                <td colSpan={2} className="border border-gray-400 p-0">
                  <EditableField value={v('root_causes')} status={s('root_causes')} multiline
                    placeholder="" onChange={(val) => onChange('root_causes', val)} />
                </td>
              </tr></tbody>
            </table>
          </div>

          <hr className="border-dashed border-gray-300 mx-4" />

          {/* ═══ SECTION 6: IMPACT ═══ */}
          <div className="p-8">
            <h2 className="font-bold text-xs text-gray-900 mb-2">6. IMPACT ASSESSMENT <span className="font-normal">(For minor deviations, focus solely on the affected elements outlined below. Other elements which are not impacted are not required to be documented):</span></h2>
            {[
              ['6.1', 'Impact on the quality of the product:', 'impact_product_quality'],
              ['6.2', 'Impact on other products manufactured/ analysed in the same facility/lab.', 'impact_other_products'],
              ['6.3', 'Impact on other batches, analysis, materials under storage, equipment, facility, systems, documents or analytical data', 'impact_other_batches'],
              ['6.4', 'Impact on quality management system, compliance and regulatory submission documents', 'impact_qms_regulatory'],
              ['6.5', 'Impact on validated state of the product, process or analytical method(s) or on stability status.', 'impact_validated_state'],
              ['6.6', 'Impact on preventive maintenance, calibration or qualification status of the equipment, utility or facility.', 'impact_pm_calibration'],
            ].map(([num, label, fid]) => (
              <div key={fid} className="mb-3">
                <p className="mb-1 ml-2">{num} {label}</p>
                <div className="ml-2">
                  <EditableField value={v(fid)} status={s(fid)} multiline placeholder="" onChange={(val) => onChange(fid, val)} />
                </div>
              </div>
            ))}
          </div>

          <hr className="border-dashed border-gray-300 mx-4" />

          {/* ═══ SECTION 7: CAPA ═══ */}
          <div className="p-8">
            <h2 className="font-bold text-xs text-gray-900 mb-3">7. CORRECTIVE AND PREVENTIVE ACTIONS</h2>
            {[
              ['Correction', 'corrections'],
              ['Corrective Action', 'corrective_actions'],
              ['Preventive action', 'preventive_actions'],
            ].map(([label, fid], i) => (
              <table key={fid} className="w-full border-collapse border border-gray-400 mb-3">
                <thead><tr>
                  <Cell header className="w-[8%]">Sl. No.</Cell>
                  <Cell header className="w-[40%]">{label}</Cell>
                  <Cell header className="w-[26%]">Responsibility (Department)</Cell>
                  <Cell header>{i === 0 ? 'Timeline' : 'Target Timeline'}</Cell>
                </tr></thead>
                <tbody><tr>
                  <Cell>1.</Cell>
                  <td colSpan={3} className="border border-gray-400 p-0">
                    <EditableField value={v(fid)} status={s(fid)} multiline placeholder="" onChange={(val) => onChange(fid, val)} />
                  </td>
                </tr></tbody>
              </table>
            ))}

            {/* 8: Conclusion */}
            <h2 className="font-bold text-xs text-gray-900 mb-2 mt-6">8. CONCLUSION:</h2>
            <div className="mb-6">
              <EditableField value={v('conclusion')} status={s('conclusion')} multiline placeholder="" onChange={(val) => onChange('conclusion', val)} />
            </div>

            {/* 9: Attachments */}
            <h2 className="font-bold text-xs text-gray-900 mb-2">9. ATTACHMENTS (if applicable):</h2>
            <table className="w-full border-collapse border border-gray-400 mb-6">
              <thead><tr><Cell header className="w-[20%] text-center">Attachment no.</Cell><Cell header>Details</Cell></tr></thead>
              <tbody>
                <tr><Cell className="text-center">1.</Cell><td className="border border-gray-400 p-0"><EditableField value="" placeholder="" onChange={() => {}} /></td></tr>
                <tr><Cell className="text-center">2.</Cell><td className="border border-gray-400 p-0"><EditableField value="" placeholder="" onChange={() => {}} /></td></tr>
              </tbody>
            </table>
          </div>

          <hr className="border-dashed border-gray-300 mx-4" />

          {/* ═══ SECTION 10, 11 ═══ */}
          <div className="p-8">
            <h2 className="font-bold text-xs text-gray-900 mb-2">10. ABBREVIATIONS:</h2>
            <div className="mb-6">
              <EditableField value={v('abbreviations')} status={s('abbreviations')} multiline placeholder="" onChange={(val) => onChange('abbreviations', val)} />
            </div>

            <h2 className="font-bold text-xs text-gray-900 mb-3">11. INVESTIGATION TEAM SIGNATURES:</h2>
            <table className="w-full border-collapse border border-gray-400">
              <thead><tr>
                <Cell header className="w-[26%]"></Cell>
                <Cell header className="text-center">Name</Cell>
                <Cell header className="text-center">Designation</Cell>
                <Cell header className="text-center">Department</Cell>
                <Cell header className="text-center">Sign &amp;<br/>Date</Cell>
              </tr></thead>
              <tbody>
                {['Prepared by\n(User Department)', 'Reviewed by\n(HOD/Designee)', 'Reviewed by\n(Investigation Team)', 'Approved by (QA)'].map(role => (
                  <tr key={role}>
                    <Cell header className="whitespace-pre-line font-semibold text-[10px]">{role}</Cell>
                    <td className="border border-gray-400 p-0"><EditableField value="" placeholder="" onChange={() => {}} /></td>
                    <td className="border border-gray-400 p-0"><EditableField value="" placeholder="" onChange={() => {}} /></td>
                    <td className="border border-gray-400 p-0"><EditableField value="" placeholder="" onChange={() => {}} /></td>
                    <td className="border border-gray-400 p-0"><EditableField value="" placeholder="" onChange={() => {}} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

        </div>
      </div>
    </div>
  );
}
