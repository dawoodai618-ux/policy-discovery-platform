// Server component shell around the streaming client surface. The page itself renders without
// JavaScript so the heading structure and the Article 50 notice are present on first paint —
// the parts a screen reader and a crawler need are not behind hydration.

import { AskClient } from "./AskClient";

export default function HomePage() {
  return <AskClient />;
}
