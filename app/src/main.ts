import { mount } from "svelte";
import App from "./App.svelte";

const target = document.getElementById("app");
if (target === null) {
  throw new Error("Nordlys shell is missing #app");
}

mount(App, { target });
