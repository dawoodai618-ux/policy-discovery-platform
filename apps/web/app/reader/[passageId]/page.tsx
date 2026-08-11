// The citation target. A claim's anchor links here, and this page resolves it to the passage —
// the last link in the chain that makes a claim checkable rather than merely plausible.
//
// Resolution happens on the server so an unentitled passage never reaches the browser at all.
// The API answers "absent" and "not yours" identically (404, by design — an existence oracle is a
// cross-tenant leak), so this page renders one not-found state for both and does not probe.

import { getPassage } from "../../../src/api/client";
import { ReaderClient } from "./ReaderClient";

const DEV_SESSION = process.env.NEXT_PUBLIC_DEV_SESSION ?? "dev-session";

export default async function ReaderPage({ params }: { params: Promise<{ passageId: string }> }) {
  const { passageId } = await params;

  let passage = null;
  try {
    passage = await getPassage(DEV_SESSION, decodeURIComponent(passageId));
  } catch {
    passage = null;
  }

  if (!passage) {
    return (
      <>
        <h1>Passage not available</h1>
        <p>
          This passage does not exist, or your account does not have access to it. If you followed a
          citation, the source may have been withdrawn since the answer was generated.
        </p>
        <p>
          <a href="/">Back to search</a>
        </p>
      </>
    );
  }

  return <ReaderClient passage={passage} />;
}
