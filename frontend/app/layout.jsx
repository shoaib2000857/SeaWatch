import "./globals.css";
import "leaflet/dist/leaflet.css";

export const metadata = {
  title: "SeaWatch Command Dashboard",
  description: "AIS + Simulated SAR fusion for dark-vessel detection"
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
