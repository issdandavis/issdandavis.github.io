export default function (eleventyConfig) {
  eleventyConfig.addPassthroughCopy({ "static": "static" });

  eleventyConfig.addFilter("money", (n) => `$${n}`);

  return {
    dir: {
      input: "src",
      output: "_site",
      includes: "_includes",
      data: "_data",
    },
    markdownTemplateEngine: "njk",
    htmlTemplateEngine: "njk",
  };
}
