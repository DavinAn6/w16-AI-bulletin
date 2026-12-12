// 7일 이내는 "오늘 / 어제 / N일 전", 그 이후는 "YYYY-MM-DD".
function formatDate(iso) {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;

  const startOfDay = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const now = new Date();
  const days = Math.round((startOfDay(now) - startOfDay(d)) / 86400000);

  if (days <= 0) return '오늘';
  if (days === 1) return '어제';
  if (days < 7) return `${days}일 전`;

  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}
