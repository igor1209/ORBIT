import { relativeTime } from "../../lib/format";

const absolute = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "medium" });

export function RelativeTime({ iso, className = "" }: { iso: string; className?: string }) {
  return (
    <time dateTime={iso} title={absolute.format(new Date(iso))} className={className}>
      {relativeTime(iso)}
    </time>
  );
}
