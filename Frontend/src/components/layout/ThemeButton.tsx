import { Moon, Sun } from "lucide-react";
import { useState } from "react";

export default function ThemeButton() {
  const [dark, setDark] = useState(
    document.documentElement.classList.contains("dark"),
  );
  function toggle() {
    document.documentElement.classList.toggle("dark", !dark);
    setDark(!dark);
    localStorage.setItem("theme", dark ? "light" : "dark");
  }
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label="Dark mode"
      aria-pressed={dark}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  );
}
