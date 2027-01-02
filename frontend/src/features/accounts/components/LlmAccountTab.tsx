import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  Callout,
  CardGrid,
  EmptyState,
  FormDialog,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { messageOf } from "../../../shared/apiErrors";
import { Loaded } from "../../../shared/Loaded";
import { providerModelsKey } from "../../../shared/llmModels";
import { llmUsageKey } from "../../../shared/llmUsage";
import { useLoad } from "../../../shared/useLoad";
import {
  CONNECTION_FAILURE_MESSAGE,
  listLlmKeys,
  listModelProviders,
  removeLlmKey,
  saveLlmKey,
  type LlmKey,
} from "../api";
import { LlmModelsCard } from "./LlmModelsCard";
import { LlmUsageCard } from "./LlmUsageCard";

const LLM_KEYS = ["llmKeys"];
const COLUMNS = "repeat(2, minmax(0, 1fr))";

/** What to set at the provider itself, since the platform cannot do it for the user. */
function KeyAdvice() {
  return (
    <Callout>
      Before you save a key, check your account at the provider:
      <Box component="ul" sx={{ m: 0, pl: tokens.space.lg }}>
        <li>
          The platform does not choose who gets the posts: a provider, or the company that runs the
          model for it, may store them or train on them. Your settings there can limit that.
        </li>
        <li>
          On OpenRouter, keep prompt logging off. Its privacy settings can also require ZDR (zero
          data retention), which leaves out companies that OpenRouter lists as keeping posts. Most
          popular models then stop working here, so it is your choice.
        </li>
        <li>
          In OpenRouter&apos;s plugin settings, keep default plugins off, web search above all: a
          plugin can send words of the posts to another service. The platform turns web search off
          in every request, but &quot;Prevent overrides&quot; there wins over it.
        </li>
        <li>On Groq, you can turn on Zero Data Retention in its data controls.</li>
        <li>Set a credit limit on a paid key.</li>
      </Box>
    </Callout>
  );
}

type KeyCardProps = { llmKey: LlmKey; onChange: (llmKey: LlmKey) => void };

function KeyForm({ llmKey, onChange }: KeyCardProps) {
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setIsSaving(true);
    setError("");
    try {
      onChange(await saveLlmKey(llmKey.provider, apiKey.trim()));
      setApiKey("");
    } catch (failure) {
      setError(messageOf(failure, CONNECTION_FAILURE_MESSAGE));
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Box
      component="form"
      onSubmit={save}
      noValidate
      sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}
    >
      <TextInputField
        label="API key"
        type="password"
        // Browsers ignore "off" on a password field and fill in the platform password.
        autoComplete="new-password"
        placeholder={llmKey.masked_key ? "Enter a new key to replace it" : undefined}
        helperText="Stored encrypted. It is never shown again and never written to logs."
        value={apiKey}
        onChange={(value) => {
          setApiKey(value);
          setError("");
        }}
        error={error}
      />
      {llmKey.masked_key && <Callout tone="success">Key saved: {llmKey.masked_key}</Callout>}
      <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
        <Button
          type="submit"
          variant="contained"
          disabled={apiKey.trim() === ""}
          loading={isSaving}
        >
          {llmKey.masked_key ? "Replace key" : "Save key"}
        </Button>
      </Box>
    </Box>
  );
}

function RemoveKeyCard({ llmKey, onChange }: KeyCardProps) {
  const [isAsking, setIsAsking] = useState(false);
  const [error, setError] = useState("");

  async function remove() {
    try {
      await removeLlmKey(llmKey.provider);
    } catch (failure) {
      setError(messageOf(failure, CONNECTION_FAILURE_MESSAGE));
      return;
    }
    onChange({ ...llmKey, masked_key: null });
  }

  function close() {
    setIsAsking(false);
    setError("");
  }

  return (
    <SectionCard title="Danger zone" danger>
      <Typography variant="body">
        Removing the key deletes it from this platform. To cancel the key itself, delete it in your{" "}
        {llmKey.label} account.
      </Typography>
      <Box>
        <Button variant="contained" color="error" onClick={() => setIsAsking(true)}>
          Remove key
        </Button>
      </Box>
      <FormDialog
        open={isAsking}
        title={`Remove your ${llmKey.label} API key?`}
        description="Runs that use this key stop before their next author. They keep what they finished and can be resumed. You can add a key again at any time."
        confirmLabel="Remove key"
        destructive
        onConfirm={remove}
        onCancel={close}
      >
        {error && (
          <Typography role="alert" variant="small" sx={{ color: "error.main" }}>
            {error}
          </Typography>
        )}
      </FormDialog>
    </SectionCard>
  );
}

/** Cards one under the other, in one of the tab's two columns. */
function CardColumn({ children }: { children: React.ReactNode }) {
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md, minWidth: 0 }}>
      {children}
    </Box>
  );
}

type LlmAccountProps = { llmKeys: LlmKey[]; onChange: KeyCardProps["onChange"] };

/** The account at the chosen provider, and beside it the models of that provider and our own. */
function LlmAccount({ llmKeys, onChange }: LlmAccountProps) {
  const [provider, setProvider] = useState("");
  const llmKey = llmKeys.find((candidate) => candidate.provider === provider) ?? llmKeys[0];

  if (!llmKey) {
    return (
      <CardGrid columns={COLUMNS}>
        <EmptyState
          title="No API key needed"
          description="No language model on this installation uses a personal API key."
        />
        <CardColumn>
          <LocalModels />
        </CardColumn>
      </CardGrid>
    );
  }
  return (
    <CardGrid columns={COLUMNS}>
      <CardColumn>
        <SectionCard
          title="Personal LLM account"
          description="An outside LLM provider works with your own account there and charges it. You can save one key for each provider."
        >
          <KeyAdvice />
          <SelectField
            label="Provider"
            value={llmKey.provider}
            onChange={setProvider}
            options={llmKeys.map(({ provider: value, label }) => ({ value, label }))}
          />
          {/* Mounted again for another provider, so a key typed for one is never saved for the other. */}
          <KeyForm key={llmKey.provider} llmKey={llmKey} onChange={onChange} />
        </SectionCard>
        {llmKey.masked_key && <LlmUsageCard llmKey={llmKey} />}
        {llmKey.masked_key && (
          <RemoveKeyCard key={llmKey.provider} llmKey={llmKey} onChange={onChange} />
        )}
      </CardColumn>
      <CardColumn>
        <LlmModelsCard
          key={llmKey.provider}
          provider={llmKey.provider}
          title={`${llmKey.label} models`}
        />
        <LocalModels />
      </CardColumn>
    </CardGrid>
  );
}

/** The models that run on the installation's own server, if it has any. */
function LocalModels() {
  const { load, retry } = useLoad(["llmModelProviders"], listModelProviders);
  return (
    <Loaded
      load={load}
      onRetry={retry}
      errorMessage="The models on our own server didn't load."
      loadingVariant="spinner"
    >
      {(providers) =>
        providers
          .filter(({ sends_posts_out }) => !sends_posts_out)
          .map(({ provider }) => (
            <LlmModelsCard
              key={provider}
              provider={provider}
              title="Models on our own server"
              isLocal
            />
          ))
      }
    </Loaded>
  );
}

/** Settings › LLM account: the user's API keys, and the models they can choose for a run. */
export function LlmAccountTab() {
  const { load, retry } = useLoad(LLM_KEYS, listLlmKeys);
  const queryClient = useQueryClient();

  function update(changed: LlmKey) {
    queryClient.setQueryData<LlmKey[]>(LLM_KEYS, (llmKeys) =>
      llmKeys?.map((llmKey) => (llmKey.provider === changed.provider ? changed : llmKey)),
    );
    // The numbers belong to the key that was there before.
    if (changed.masked_key)
      void queryClient.resetQueries({ queryKey: llmUsageKey(changed.provider) });
    else queryClient.removeQueries({ queryKey: llmUsageKey(changed.provider) });
    // A provider may list its models only to a key.
    void queryClient.invalidateQueries({ queryKey: providerModelsKey(changed.provider) });
  }

  return (
    <Loaded
      load={load}
      onRetry={retry}
      errorMessage="Your API keys didn't load."
      loadingVariant="spinner"
    >
      {(llmKeys) => <LlmAccount llmKeys={llmKeys} onChange={update} />}
    </Loaded>
  );
}
