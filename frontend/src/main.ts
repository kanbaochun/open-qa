// 兼容麒麟系统旧版火狐（Firefox 78 ESR）：补齐 structuredClone 等新 API
import "core-js/stable";
import "core-js/actual/structured-clone";
import "./utils/browserCompat";

import { createApp } from "vue";
import { createPinia } from "pinia";
import ElementPlus from "element-plus";
import "element-plus/dist/index.css";

import App from "./App.vue";
import router from "./router";

const app = createApp(App);
app.use(createPinia());
app.use(router);
app.use(ElementPlus);
app.mount("#app");
