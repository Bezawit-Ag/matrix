/**
 * Map common status, risk, or tier labels to semantic Badge variants.
 */
export function getStatusBadgeVariant(status) {
  const normalized = String(status || '').toLowerCase();
  if (
    [
      'healthy',
      'completed',
      'improved',
      'excellent',
      'good',
      'low',
      'normal',
      'stable',
    ].includes(normalized)
  ) {
    return 'success';
  }
  if (
    ['warning', 'medium', 'moderate', 'fair', 'active', 'needs review'].includes(
      normalized
    )
  ) {
    return 'warning';
  }
  if (
    ['attention', 'critical', 'high', 'high churn', 'poor', 'regressed'].includes(
      normalized
    )
  ) {
    return 'danger';
  }
  return 'neutral';
}
