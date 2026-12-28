-- Выполняет роль чтения после установки контекста внутри транзакции.
-- Параметры: дело, вопрос, вектор вопроса в том же пространстве, размер выдачи.
PREPARE polis_search(uuid,text,vector,int) AS
WITH scope AS MATERIALIZED (
 SELECT x.* FROM polis.chunks x WHERE x.claim_id=$1 AND NOT EXISTS
 (SELECT 1 FROM polis.versions v WHERE v.claim_id=x.claim_id AND v.document_id=x.document_id AND v.seq>x.seq)
), ranked AS (
 SELECT *,row_number() OVER (ORDER BY embedding <=> $3,document_id,page,part) AS sem,
 row_number() OVER (ORDER BY ts_rank_cd(tokens,plainto_tsquery('russian',$2)) DESC,document_id,page,part) AS lex,
 tokens @@ plainto_tsquery('russian',$2) AS hit FROM scope
)
SELECT document_id,seq,page,part,body,1.0/(60+sem)+CASE WHEN hit THEN 1.0/(60+lex) ELSE 0 END AS score
FROM ranked ORDER BY score DESC,document_id,page,part LIMIT greatest(1,least($4,20));
