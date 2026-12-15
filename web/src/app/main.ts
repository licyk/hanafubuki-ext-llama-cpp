import { createApp } from "vue";
import * as frame from "@hanafubuki/extension-sdk/frame";
import { frameUi } from "@hanafubuki/extension-sdk/ui";
import App from "./App.vue";
import "./style.css";

const app = createApp(App).use(frameUi(frame));
app.mount("#app");
window.addEventListener("pagehide", () => app.unmount(), { once: true });
