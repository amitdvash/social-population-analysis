import type { components } from "../api/schema";
import { Callout } from "../design-system";
import { formatCount } from "./format";
import { PaidPrice } from "./PaidPrice";

export type OutsideModel = Pick<
  components["schemas"]["ModelOut"],
  "provider" | "provider_label" | "model" | "price"
>;

type SendPostsNoticeProps = {
  model: OutsideModel;
  /** Undefined for a run that goes on: it counts batches, which need not be one author each. */
  authors?: number;
};

/** What a run on an outside provider's model does with the posts and the user's money. */
export function SendPostsNotice({ model, authors }: SendPostsNoticeProps) {
  const { provider_label: provider } = model;
  const whose =
    authors === undefined
      ? "Posts of the authors that are not finished yet"
      : `Posts of up to ${formatCount(authors)} ${authors === 1 ? "author" : "authors"}`;
  return (
    <>
      <Callout tone="warning">
        {whose} will be sent to {provider}, a third party. {provider} and the company that runs the
        model may store them or use them for training.
      </Callout>
      {model.price === "paid" && (
        <Callout>
          <PaidPrice model={model} />
        </Callout>
      )}
    </>
  );
}
