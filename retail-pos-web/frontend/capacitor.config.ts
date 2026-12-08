import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.retailpro.pos",
  appName: "RetailPro POS",
  webDir: "dist",
  server: {
    // http://localhost is a W3C Secure Context (allows Camera barcode scanning)
    // while allowing cleartext HTTP fetch() to the PC's Wi-Fi LAN IP (192.168.x.x:8010)
    androidScheme: "http",
    cleartext: true,
  },
  android: {
    allowMixedContent: true,
  },
};

export default config;
