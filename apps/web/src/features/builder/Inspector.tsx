import { useId, useState } from "react";
import { TextArea, TextField } from "../../components/ui/Field";
import type { JsonSchema, NodeTypeInfo } from "./api";
import type { OrbitNode } from "./convert";
import { useBuilderStore } from "./store";

type Config = Record<string, unknown>;

export function Inspector({ nodeTypes }: { nodeTypes: NodeTypeInfo[] }) {
  const nodes = useBuilderStore((s) => s.nodes);
  const edgeCount = useBuilderStore((s) => s.edges.length);
  const issueCount = useBuilderStore((s) => s.issues.length);
  const selected = nodes.filter((n) => n.selected);
  const node = selected.length === 1 ? selected[0] : undefined;

  return (
    <aside
      aria-label="Inspector"
      className="flex w-80 shrink-0 flex-col overflow-y-auto border-l border-line bg-ink-950"
    >
      {node ? (
        <NodeInspector
          key={node.id}
          node={node}
          spec={nodeTypes.find((t) => t.type === node.data.nodeType)}
        />
      ) : (
        <div className="p-4">
          <h2 className="mb-3 text-[12px] font-medium text-fg-muted">Workflow</h2>
          <dl className="grid grid-cols-[1fr_auto] gap-y-2 text-[13px]">
            <dt className="text-fg-muted">Nodes</dt>
            <dd className="tabular-nums">{nodes.length}</dd>
            <dt className="text-fg-muted">Connections</dt>
            <dd className="tabular-nums">{edgeCount}</dd>
            <dt className="text-fg-muted">Issues at last save</dt>
            <dd className="tabular-nums">{issueCount}</dd>
          </dl>
          <p className="mt-4 text-[12px] text-fg-subtle">
            {selected.length > 1
              ? `${selected.length} nodes selected. Select one node to edit it.`
              : "Select a node to edit its name and configuration."}
          </p>
        </div>
      )}
    </aside>
  );
}

function NodeInspector({ node, spec }: { node: OrbitNode; spec: NodeTypeInfo | undefined }) {
  const update = useBuilderStore((s) => s.updateNodeData);
  const setConfig = (config: Config, key: string) => update(node.id, { config }, key);
  const schema = spec?.config_schema;

  return (
    <div className="flex flex-col gap-4 p-4">
      <h2 className="text-[12px] font-medium text-fg-muted">Node</h2>
      <TextField
        label="Name"
        value={node.data.name}
        maxLength={200}
        onChange={(e) => update(node.id, { name: e.target.value }, "name")}
        error={node.data.name.trim() ? null : "Name is required"}
      />
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[12px]">
        <dt className="text-fg-muted">ID</dt>
        <dd className="truncate font-mono text-fg">{node.id}</dd>
        <dt className="text-fg-muted">Type</dt>
        <dd className="truncate font-mono text-fg">{node.data.nodeType}</dd>
      </dl>
      <h3 className="border-t border-line pt-4 text-[12px] font-medium text-fg-muted">
        Configuration
      </h3>
      {schema?.properties && Object.keys(schema.properties).length > 0 && (
        <SchemaFields schema={schema} config={node.data.config} onChange={setConfig} />
      )}
      <JsonConfigEditor
        label={schema?.properties ? "Advanced JSON" : "Config JSON"}
        config={node.data.config}
        onChange={(c) => setConfig(c, "json")}
      />
    </div>
  );
}

// --- Schema-driven fields -------------------------------------------------------------

type FieldKind = "string" | "number" | "integer" | "boolean" | "enum";

/** Follow Pydantic's `$ref` into `$defs` and unwrap `Optional[X]` (anyOf X | null). */
function resolve(s: JsonSchema, root: JsonSchema): JsonSchema {
  const meta = { title: s.title, description: s.description, default: s.default };
  if (s.$ref) {
    const target = root.$defs?.[s.$ref.split("/").pop() ?? ""];
    return target ? { ...target, ...strip(meta) } : s;
  }
  const options = s.anyOf?.filter((o) => o.type !== "null");
  if (options?.length === 1 && options[0]) return { ...resolve(options[0], root), ...strip(meta) };
  return s;
}
const strip = (o: Record<string, unknown>) =>
  Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined));

function kindOf(s: JsonSchema): FieldKind | null {
  if (s.enum) return "enum";
  return s.type === "string" || s.type === "number" || s.type === "integer" || s.type === "boolean"
    ? s.type
    : null;
}

function SchemaFields({
  schema,
  config,
  onChange,
}: {
  schema: JsonSchema;
  config: Config;
  onChange: (c: Config, key: string) => void;
}) {
  const required = new Set(schema.required ?? []);
  const unsupported: string[] = [];
  const fields = Object.entries(schema.properties ?? {}).flatMap(([key, raw]) => {
    const s = resolve(raw, schema);
    const kind = kindOf(s);
    if (!kind) {
      unsupported.push(key);
      return [];
    }
    const set = (v: unknown) => {
      const next = Object.fromEntries(Object.entries(config).filter(([k]) => k !== key));
      if (v !== undefined) next[key] = v;
      onChange(next, `config.${key}`);
    };
    return [
      <SchemaField
        key={key}
        label={`${s.title ?? key}${required.has(key) ? " *" : ""}`}
        hint={s.description}
        kind={kind}
        schema={s}
        required={required.has(key)}
        value={config[key]}
        onChange={set}
      />,
    ];
  });

  return (
    <div className="flex flex-col gap-3">
      {fields}
      {required.size > 0 && <p className="text-[11px] text-fg-subtle">* Required</p>}
      {unsupported.length > 0 && (
        <p className="text-[11px] text-fg-subtle">
          Edit {unsupported.join(", ")} in the JSON below.
        </p>
      )}
    </div>
  );
}

function SchemaField({
  label,
  hint,
  kind,
  schema,
  required,
  value,
  onChange,
}: {
  label: string;
  hint: string | undefined;
  kind: FieldKind;
  schema: JsonSchema;
  required: boolean;
  value: unknown;
  onChange: (v: unknown) => void;
}) {
  const id = useId();
  if (kind === "boolean") {
    return (
      <label htmlFor={id} className="flex items-center gap-2 text-[12px] font-medium text-fg-muted">
        <input
          id={id}
          type="checkbox"
          checked={value === true}
          onChange={(e) => onChange(e.target.checked)}
          className="size-4 accent-flare"
        />
        {label}
      </label>
    );
  }
  if (kind === "enum") {
    const options = schema.enum ?? [];
    const index = options.findIndex((o) => o === value);
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-[12px] font-medium text-fg-muted">
          {label}
        </label>
        <select
          id={id}
          required={required}
          value={index}
          onChange={(e) => {
            const i = Number(e.target.value);
            onChange(i < 0 ? undefined : options[i]);
          }}
          className="h-9 rounded-md border border-line bg-ink-900 px-2 text-[13px] text-fg hover:border-line-strong focus:border-fg-subtle focus:outline-none"
        >
          <option value={-1}>—</option>
          {options.map((o, i) => (
            <option key={i} value={i}>
              {String(o)}
            </option>
          ))}
        </select>
        {hint && <p className="text-[12px] text-fg-subtle">{hint}</p>}
      </div>
    );
  }
  const numeric = kind !== "string";
  return (
    <TextField
      label={label}
      hint={hint}
      required={required}
      type={numeric ? "number" : "text"}
      step={kind === "integer" ? 1 : "any"}
      value={typeof value === "string" || typeof value === "number" ? value : ""}
      placeholder={schema.default !== undefined ? `Default: ${String(schema.default)}` : undefined}
      onChange={(e) => {
        const raw = e.target.value;
        if (raw === "") onChange(undefined);
        else onChange(numeric ? Number(raw) : raw);
      }}
    />
  );
}

// --- Raw JSON fallback ----------------------------------------------------------------

function JsonConfigEditor({
  label,
  config,
  onChange,
}: {
  label: string;
  config: Config;
  onChange: (c: Config) => void;
}) {
  const serialized = JSON.stringify(config, null, 2);
  const [seen, setSeen] = useState(serialized);
  const [text, setText] = useState(serialized);
  const [error, setError] = useState<string | null>(null);

  // Config changed elsewhere (a field above, undo): show it unless the text already says the same.
  if (serialized !== seen) {
    setSeen(serialized);
    if (
      parseObject(text) === null ||
      JSON.stringify(parseObject(text)) !== JSON.stringify(config)
    ) {
      setText(serialized);
      setError(null);
    }
  }

  return (
    <TextArea
      label={label}
      rows={8}
      spellCheck={false}
      value={text}
      error={error}
      onChange={(e) => {
        setText(e.target.value);
        const parsed = parseObject(e.target.value);
        if (parsed === null) {
          setError('Enter a JSON object, e.g. {"key": "value"}. Changes apply once it parses.');
          return;
        }
        setError(null);
        onChange(parsed);
      }}
    />
  );
}

function parseObject(text: string): Config | null {
  try {
    const v: unknown = JSON.parse(text);
    return v && typeof v === "object" && !Array.isArray(v) ? (v as Config) : null;
  } catch {
    return null;
  }
}
