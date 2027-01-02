import Box from "@mui/material/Box";
import MuiLink from "@mui/material/Link";
import Typography from "@mui/material/Typography";

import { Callout, KeyValueList, PageHeader, SectionCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { getVersion, useUpdate, type Release, type Version } from "../api";

const UPDATE_COMMAND = "./setup.sh";

function versionItems({ version, later_changes, commit }: Version) {
  const items = [{ label: "Version", value: versionText(version, later_changes, commit) }];
  // For whoever deploys: which code runs, when the version alone doesn't say it.
  return commit ? [...items, { label: "Code", value: commit }] : items;
}

function versionText(version: string | null, laterChanges: number, commit: string | null) {
  if (version === null) return commit ? "From before the first version" : "Development";
  if (laterChanges === 0) return version;
  return `${version} + ${laterChanges} newer ${laterChanges === 1 ? "change" : "changes"}`;
}

function NewRelease({ release }: { release: Release }) {
  return (
    <>
      <SectionCard
        title={`Version ${release.version} is available`}
        description={`Released ${formatDate(release.published_at)}`}
      >
        <Typography variant="body" sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
          {release.notes || "This version has no notes."}
        </Typography>
        <MuiLink href={release.url} target="_blank" rel="noreferrer" variant="body" color="inherit">
          Open on GitHub
        </MuiLink>
      </SectionCard>
      <SectionCard title="How to install it">
        <Typography variant="body">
          On the computer that runs the system, open a terminal in the installation&apos;s folder
          and run:
        </Typography>
        <Box component="pre" sx={{ m: 0, overflowX: "auto" }}>
          <code>{UPDATE_COMMAND}</code>
        </Box>
        <Typography variant="body">
          It keeps your data, accounts and settings. On a server it may ask for your sudo password.
        </Typography>
        <Callout tone="warning">
          The site is down for a short time, and analyses that are running can stop. Each keeps what
          it finished, and Resume run on its page continues it.
        </Callout>
      </SectionCard>
    </>
  );
}

function Updates({ followsReleases }: { followsReleases: boolean }) {
  const { load, retry, isOff } = useUpdate();

  if (!followsReleases) {
    return (
      <Callout>
        This site gets new changes before they come out in a version, so it doesn&apos;t announce
        new versions.
      </Callout>
    );
  }
  if (isOff) {
    return (
      <Callout>
        The check for new versions is off. To turn it on, go to Features and turn on New version
        notice.
      </Callout>
    );
  }
  return (
    <Loaded
      load={load}
      onRetry={retry}
      errorMessage="The check for a new version didn't load."
      loadingVariant="spinner"
    >
      {({ release, check_failed }) => {
        if (release) return <NewRelease release={release} />;
        if (check_failed) {
          return (
            <Callout tone="warning">
              The server could not check for new versions, so there may be one. It needs internet
              access to GitHub, and tries again within about an hour.
            </Callout>
          );
        }
        return <Callout>No newer version was found. The server checks once a day.</Callout>;
      }}
    </Loaded>
  );
}

/** Admin › Version: what this installation runs, and what a newer version brings. */
export function VersionPage() {
  const { load, retry } = useLoad(["version"], getVersion);

  return (
    <>
      <PageHeader title="Version" description="The version of the system that this site runs." />
      <Loaded
        load={load}
        onRetry={retry}
        errorMessage="The version didn't load."
        loadingVariant="spinner"
      >
        {(version) => (
          <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.lg }}>
            <SectionCard title="This installation">
              <KeyValueList items={versionItems(version)} />
            </SectionCard>
            <Updates followsReleases={version.update_channel === "releases"} />
          </Box>
        )}
      </Loaded>
    </>
  );
}
