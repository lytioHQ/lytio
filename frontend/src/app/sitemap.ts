import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: "https://lytio.co", changeFrequency: "weekly", priority: 1 },
    { url: "https://lytio.co/demo", changeFrequency: "monthly", priority: 0.9 },
  ];
}
