export default {
  devIndicators: false,
  poweredByHeader: false,
  ...(process.env.AT_CONTAINER === "1" ? { output: "standalone" } : {}),
};
