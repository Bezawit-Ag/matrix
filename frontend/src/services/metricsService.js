import { apiClient, ApiError } from './apiClient';

function indexCollectors(metricsList = []) {
  const map = {};
  for (const item of metricsList) {
    map[item.collector_id] = item;
  }
  return map;
}

/**
 * Fetch real overview metrics and GQM evaluation for an analyzed repository version.
 */
export async function getOverviewMetrics(repoId, versionId = null) {
  const query = versionId ? `?version=${encodeURIComponent(versionId)}` : '';
  let data;
  try {
    data = await apiClient.get(`/repositories/${repoId}/metrics${query}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return { analyzed: false, message: err.message };
    }
    throw err;
  }

  const byId = indexCollectors(data.metrics);
  const loc = byId.loc_metrics?.summary_json || {};
  const locDetails = byId.loc_metrics?.details_json || {};
  const comp = byId.complexity_metrics?.summary_json || {};
  const compDetails = byId.complexity_metrics?.details_json || {};
  const oo = byId.oo_metrics?.summary_json || {};
  const qual = byId.quality_metrics?.summary_json || {};
  const cost = byId.cost_effort_metrics?.summary_json || {};

  const totalSloc = loc.total_sloc || 0;
  const languageBreakdown = (locDetails.language_breakdown || []).map((lang) => ({
    name: lang.language,
    value: totalSloc > 0 ? Math.round((lang.sloc / totalSloc) * 1000) / 10 : 0,
    lines: lang.sloc,
  }));

  const fileLocMap = new Map(
    (locDetails.files || []).map((f) => [f.file_path, f])
  );
  const hotspots = (compDetails.lowest_maintainability_files || [])
    .slice(0, 15)
    .map((f, idx) => {
      const mi = f.maintainability_index;
      const cc = f.avg_cyclomatic_complexity;
      const risk = mi < 50 || cc > 15 ? 'High' : mi < 65 || cc > 10 ? 'Medium' : 'Low';
      return {
        id: `hs-${idx}`,
        filePath: f.file_path,
        language: f.language,
        sloc: fileLocMap.get(f.file_path)?.sloc ?? f.sloc,
        complexity: cc,
        maintainability: mi,
        halsteadVolume: f.halstead_volume,
        risk,
      };
    });

  return {
    analyzed: true,
    analysisRunId: data.analysis_run_id,
    versionRef: data.version_ref,
    commitSha: data.commit_sha,
    kpis: [
      {
        id: 'sloc',
        label: 'Source Lines (SLOC)',
        value: Number(loc.total_sloc || 0).toLocaleString(),
        subtitle: `${loc.files_analyzed || 0} source files • ${Number(loc.total_lines || 0).toLocaleString()} total lines`,
      },
      {
        id: 'complexity',
        label: 'Avg. Cyclomatic Complexity',
        value: comp.average_cyclomatic_complexity ?? 'N/A',
        subtitle: `Max CC: ${comp.max_cyclomatic_complexity ?? '—'} • ${comp.functions_analyzed || 0} functions`,
      },
      {
        id: 'maintainability',
        label: 'Maintainability Index',
        value: comp.maintainability_index ?? 'N/A',
        subtitle: `Duplication: ${qual.duplication_percentage ?? 0}% • ${oo.classes_analyzed || 0} classes`,
      },
      {
        id: 'effort',
        label: 'COCOMO Effort Estimate',
        value:
          cost.effort_estimate_person_months != null
            ? `${cost.effort_estimate_person_months} PM`
            : 'N/A',
        subtitle: `${cost.effort_estimate_hours ?? 0} hrs (${cost.estimated_schedule_months ?? 0} mo)`,
      },
    ],
    languageBreakdown,
    topComplexFunctions: (compDetails.top_complex_functions || []).slice(0, 10),
    hotspots,
    gqmEvaluation: data.gqm_evaluation || [],
    rawMetrics: data.metrics,
  };
}

/**
 * Fetch detailed category metrics from FastAPI:
 * 'complexity' | 'oo' | 'quality' | 'governance'
 */
export async function getMetricCategoryDetails(repoId, category, versionId = null) {
  const query = versionId ? `?version=${encodeURIComponent(versionId)}` : '';
  let data;
  try {
    data = await apiClient.get(`/repositories/${repoId}/metrics${query}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return { analyzed: false, message: err.message };
    }
    throw err;
  }

  const byId = indexCollectors(data.metrics);
  const loc = byId.loc_metrics?.summary_json || {};
  const locDetails = byId.loc_metrics?.details_json || {};
  const comp = byId.complexity_metrics?.summary_json || {};
  const compDetails = byId.complexity_metrics?.details_json || {};
  const oo = byId.oo_metrics?.summary_json || {};
  const ooDetails = byId.oo_metrics?.details_json || {};
  const qual = byId.quality_metrics?.summary_json || {};
  const qualDetails = byId.quality_metrics?.details_json || {};
  const req = byId.requirements_change_metrics?.summary_json || {};
  const reqDetails = byId.requirements_change_metrics?.details_json || {};
  const cost = byId.cost_effort_metrics?.summary_json || {};
  const costDetails = byId.cost_effort_metrics?.details_json || {};

  if (category === 'complexity') {
    const funcs = compDetails.top_complex_functions || [];
    return {
      analyzed: true,
      versionRef: data.version_ref,
      title: 'Size, Complexity & Maintainability',
      description:
        'Lines of Code, McCabe Cyclomatic Complexity, Halstead Metrics, Maintainability Index, and Function Points.',
      summaryCards: [
        { label: 'Total SLOC', value: loc.total_sloc != null ? Number(loc.total_sloc).toLocaleString() : 'not available', subtitle: `${loc.total_comment_lines ?? '—'} comments • ${loc.total_blank_lines ?? '—'} blank` },
        { label: 'Avg. Cyclomatic', value: comp.average_cyclomatic_complexity ?? 'not available', subtitle: `Max: ${comp.max_cyclomatic_complexity ?? '—'} (${comp.functions_above_cc_15 ?? '—'} > 15)` },
        { label: 'Maintainability Index', value: comp.maintainability_index ?? 'not available', subtitle: `Halstead Vol: ${comp.halstead_total_volume != null ? Number(comp.halstead_total_volume).toLocaleString() : 'not available'}` },
        { label: 'Function Points (UFP)', value: comp.unadjusted_function_points ?? 'not available', subtitle: comp.function_points_method || 'Structural proxy' },
      ],
      chartData: (compDetails.lowest_maintainability_files || []).slice(0, 10).map((f) => ({
        name: f.file_path.split('/').pop(),
        maintainability: f.maintainability_index,
        complexity: f.avg_cyclomatic_complexity,
      })),
      chartBars: [
        { dataKey: 'maintainability', name: 'Maintainability Index', color: '#4f46e5' },
        { dataKey: 'complexity', name: 'Avg. Complexity', color: '#f59e0b' },
      ],
      rows: funcs.map((fn, idx) => ({
        id: `fn-${idx}`,
        name: fn.name,
        file: fn.file_path,
        cyclomatic: fn.cyclomatic_complexity,
        loc: fn.loc,
        status:
          fn.cyclomatic_complexity > 15
            ? 'Critical'
            : fn.cyclomatic_complexity > 10
            ? 'Moderate'
            : 'Normal',
      })),
      unavailableReasons: {},
    };
  }

  if (category === 'oo') {
    const classes = ooDetails.classes || [];
    return {
      analyzed: true,
      versionRef: data.version_ref,
      title: 'Object-Oriented Metrics (CK Suite)',
      description:
        'Weighted Methods per Class (WMC), Inheritance Depth (DIT), Number of Children (NOC), Coupling (CBO), RFC, and LCOM4.',
      summaryCards: [
        { label: 'Avg. WMC', value: oo.avg_wmc ?? 'Unavailable', subtitle: `${oo.classes_analyzed ?? 0} classes • Max WMC: ${oo.max_wmc ?? '—'}` },
        { label: 'Avg. DIT / NOC', value: oo.avg_dit != null ? `${oo.avg_dit} / ${oo.avg_noc}` : 'Unavailable', subtitle: `Max DIT: ${oo.max_dit ?? '—'} • Max NOC: ${oo.max_noc ?? '—'}` },
        { label: 'Avg. Coupling (CBO)', value: oo.avg_cbo ?? 'Unavailable', subtitle: `Max CBO: ${oo.max_cbo ?? '—'} (Target <= 8)` },
        { label: 'Avg. RFC / LCOM4', value: oo.avg_rfc != null ? `${oo.avg_rfc} / ${oo.avg_lcom}` : 'Unavailable', subtitle: `Max LCOM4: ${oo.max_lcom ?? '—'}` },
      ],
      chartData: classes.slice(0, 10).map((c) => ({
        name: c.class_name,
        wmc: c.wmc,
        cbo: c.cbo,
        rfc: c.rfc,
      })),
      chartBars: [
        { dataKey: 'wmc', name: 'WMC', color: '#4f46e5' },
        { dataKey: 'cbo', name: 'CBO', color: '#0ea5e9' },
        { dataKey: 'rfc', name: 'RFC', color: '#10b981' },
      ],
      rows: classes.map((c, idx) => ({
        id: `cls-${idx}`,
        name: c.class_name,
        file: c.file_path,
        wmc: c.wmc,
        dit: c.dit,
        noc: c.noc,
        cbo: c.cbo,
        rfc: c.rfc,
        lcom: c.lcom,
        status: c.cbo > 12 || c.wmc > 35 ? 'High' : c.cbo > 8 || c.lcom > 2 ? 'Moderate' : 'Normal',
      })),
      unavailableReasons: oo.note ? { classes: oo.note } : {},
    };
  }

  if (category === 'quality') {
    return {
      analyzed: true,
      versionRef: data.version_ref,
      title: 'Quality, Testing & Defect Metrics',
      description:
        'Code Duplication, Defect Density, Mean Time to Repair (MTTR), Defect Removal Efficiency (DRE), Test Coverage, and Pass Rate.',
      summaryCards: [
        { label: 'Code Duplication', value: qual.duplication_percentage != null ? `${qual.duplication_percentage}%` : 'not available', subtitle: qual.duplicated_lines != null ? `${qual.duplicated_lines} duplicated lines (${qual.duplicated_blocks ?? 0} blocks)` : 'not available' },
        { label: 'Defect Density', value: qual.defect_density_per_ksloc ?? 'not available', subtitle: qual.bug_issues_found != null ? `${qual.bug_issues_found} bug issues found` : 'not available' },
        { label: 'MTTR / DRE', value: qual.mttr_hours != null ? `${qual.mttr_hours}h` : 'not available', subtitle: `DRE: ${qual.defect_removal_efficiency_pct != null ? `${qual.defect_removal_efficiency_pct}%` : 'not available'}` },
        { label: 'Test Coverage / Pass Rate', value: qual.test_coverage_pct != null ? `${qual.test_coverage_pct}%` : 'not available', subtitle: `${qual.test_files_count ?? '—'} test files • Pass: ${qual.test_pass_rate_pct != null ? `${qual.test_pass_rate_pct}%` : 'not available'}` },
      ],
      chartData: (locDetails.language_breakdown || []).map((l) => ({
        name: l.language,
        sloc: l.sloc,
        comments: l.comment_lines,
      })),
      chartBars: [
        { dataKey: 'sloc', name: 'SLOC', color: '#4f46e5' },
        { dataKey: 'comments', name: 'Comments', color: '#10b981' },
      ],
      rows: (locDetails.files || []).slice(0, 25).map((f, idx) => ({
        id: `qf-${idx}`,
        name: f.file_path.split('/').pop(),
        file: f.file_path,
        language: f.language,
        sloc: f.sloc,
        comments: f.comment_lines,
        blanks: f.blank_lines,
        status: 'Measured',
      })),
      unavailableReasons: qualDetails.unavailable_reasons || {},
    };
  }

  return {
    analyzed: true,
    versionRef: data.version_ref,
    title: 'Requirements Change, Effort & Cost Metrics',
    description:
      'Requirements Volatility, Stability, Closure Rate, Change Impact, Traceability Coverage, Review Efficiency, COCOMO Effort, and Variances.',
    summaryCards: [
      { label: 'Change Impact / Traceability', value: req.change_impact_avg_files_per_commit != null ? `${req.change_impact_avg_files_per_commit} files` : 'Unavailable', subtitle: `Traceability: ${req.traceability_coverage_pct ?? '—'}% (${req.commits_analyzed ?? 0} commits)` },
      { label: 'Volatility / Stability', value: req.requirements_volatility_pct != null ? `${req.requirements_volatility_pct}%` : 'Unavailable', subtitle: `Stability: ${req.requirement_stability_pct != null ? `${req.requirement_stability_pct}%` : 'Unavailable'} • Closure: ${req.change_request_closure_rate_pct != null ? `${req.change_request_closure_rate_pct}%` : 'Unavailable'}` },
      { label: 'COCOMO Effort Estimate', value: cost.effort_estimate_person_months != null ? `${cost.effort_estimate_person_months} PM` : 'N/A', subtitle: `${cost.effort_estimate_hours ?? 0} dev hrs • Review Eff: ${cost.review_efficiency_pct != null ? `${cost.review_efficiency_pct}%` : 'Unavailable'}` },
      { label: 'Schedule / Cost Variance', value: cost.schedule_variance_pct != null ? `${cost.schedule_variance_pct}%` : 'Unavailable', subtitle: `Cost Var: ${cost.cost_variance_pct != null ? `${cost.cost_variance_pct}%` : 'Unavailable'}` },
    ],
    chartData: (reqDetails.top_churn_files || []).slice(0, 10).map((f) => ({
      name: f.file_path.split('/').pop(),
      commits: f.commits,
      insertions: f.insertions,
      deletions: f.deletions,
    })),
    chartBars: [
      { dataKey: 'insertions', name: '+Insertions', color: '#10b981' },
      { dataKey: 'deletions', name: '-Deletions', color: '#f43f5e' },
    ],
    rows: (reqDetails.top_churn_files || []).map((f, idx) => ({
      id: `ch-${idx}`,
      name: f.file_path.split('/').pop(),
      file: f.file_path,
      commits: f.commits,
      added: f.insertions,
      deleted: f.deletions,
      status: f.commits >= 10 ? 'High Churn' : 'Active',
    })),
    unavailableReasons: {
      ...(reqDetails.unavailable_reasons || {}),
      ...(costDetails.unavailable_reasons || {}),
    },
  };
}
