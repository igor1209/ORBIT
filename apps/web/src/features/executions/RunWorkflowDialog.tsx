import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { Button } from "../../components/ui/Button";
import { Dialog } from "../../components/ui/Dialog";
import { errorMessage } from "../../components/ui/ErrorNotice";
import { TextArea } from "../../components/ui/Field";
import { toast } from "../../components/ui/Toast";
import { executions } from "../../lib/api";

export function RunWorkflowDialog({
  open,
  onClose,
  orgId,
  workflowId,
  version,
}: {
  open: boolean;
  onClose: () => void;
  orgId: string;
  workflowId: string;
  version: number;
}) {
  const [input, setInput] = useState("{}");
  const [parseError, setParseError] = useState<string | null>(null);
  // One key per dialog session: a double-click or network retry cannot start two runs.
  const [idempotencyKey, setKey] = useState(() => crypto.randomUUID());
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const run = useMutation({
    mutationFn: (payload: unknown) => executions.run(orgId, workflowId, payload, idempotencyKey),
    onSuccess: (e) => {
      toast.success("Execution started");
      void queryClient.invalidateQueries({ queryKey: ["executions", orgId] });
      setKey(crypto.randomUUID());
      onClose();
      void navigate(`/executions/${e.id}`);
    },
  });

  function submit() {
    let payload: unknown;
    try {
      payload = JSON.parse(input);
    } catch {
      setParseError("This is not valid JSON.");
      return;
    }
    if (typeof payload !== "object" || payload === null || Array.isArray(payload)) {
      setParseError("The input must be a JSON object.");
      return;
    }
    setParseError(null);
    run.mutate(payload);
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Run version ${version}`}
      description="Starts the Manual Trigger with this input. External calls in the workflow are real."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" onClick={submit} loading={run.isPending}>
            Run workflow
          </Button>
        </>
      }
    >
      <TextArea
        label="Input (JSON object)"
        rows={8}
        value={input}
        onChange={(e) => {
          setInput(e.target.value);
          setParseError(null);
        }}
        error={parseError ?? (run.isError ? errorMessage(run.error) : null)}
        spellCheck={false}
      />
    </Dialog>
  );
}
