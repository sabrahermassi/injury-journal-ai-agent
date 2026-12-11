import { useState } from "react";
import AssistantPage from "./assistant/AssistantPage";
import SearchPage from "./semantic-search/SearchPage";

type Page = "assistant" | "journal";

// Two tabs: the Assistant for questions, the Journal to browse notes with exact filters.
// The Ask tab is gone: the Assistant's askNotes tool runs the same code.
function App() {
  const [page, setPage] = useState<Page>("assistant");
  return (
    <>
      <nav className="menu">
        <button type="button" aria-pressed={page === "assistant"} onClick={() => setPage("assistant")}>
          Assistant
        </button>
        <button type="button" aria-pressed={page === "journal"} onClick={() => setPage("journal")}>
          Journal
        </button>
      </nav>
      {page === "assistant" ? <AssistantPage /> : <SearchPage />}
    </>
  );
}

export default App;
