# Paridade R × Python (§9.2): roda o CA e o HCPC do FactoMineR nas tabelas
# fictícias geradas pelo teste e grava autovalores, coordenadas e grupos.
# Uso: Rscript paridade_hcpc.R <pasta>
suppressMessages(library(FactoMineR))
pasta <- commandArgs(TRUE)[1]
arquivos <- sort(list.files(pasta, pattern = "^t[0-9]+\\.csv$"))
saida <- c()
for (arq in arquivos) {
  id <- sub("\\.csv$", "", arq)
  t <- as.matrix(read.csv(file.path(pasta, arq), row.names = 1, check.names = FALSE))
  t <- t[rowSums(t) > 0, colSums(t) > 0, drop = FALSE]
  if (ncol(t) < 3) next
  a <- CA(t, ncp = 2, graph = FALSE)
  saida <- c(saida, paste(id, "eig", paste(sprintf("%.10f", a$eig[, 1]), collapse = " "), sep = ";"))
  saida <- c(saida, paste(id, "row", paste(sprintf("%.10f", t(a$row$coord)), collapse = " "), sep = ";"))
  saida <- c(saida, paste(id, "col", paste(sprintf("%.10f", t(a$col$coord)), collapse = " "), sep = ";"))
  for (k in 3:5) {
    h <- tryCatch(
      HCPC(a, nb.clust = k, consol = TRUE, graph = FALSE, description = FALSE),
      error = function(e) NULL
    )
    if (is.null(h)) next
    cl <- as.integer(h$data.clust[rownames(t), "clust"])
    saida <- c(saida, paste(id, paste0("k", k), paste(cl, collapse = " "), sep = ";"))
  }
}
writeLines(saida, file.path(pasta, "saida_r.txt"))
