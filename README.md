# Project-Data-Operations

#	Pergunta	                                                                                                  Métrica
1	Qual o % de chamados resolvidos fora do SLA em cada prioridade e site? 	                                      chamados fora do prazo / total do grupo
2	Quanto tempo leva, em média e na mediana, da abertura até a primeira resposta em cada site?	                  primeira resposta − abertura (em horas)
3	Quanto tempo leva a resolução, por prioridade, comparada ao prazo do SLA?	                                  fechamento − abertura, contra o prazo da prioridade
4	Quantos chamados cada técnico resolve por turno, por prioridade? E isso varia entre os sites?	              chamados resolvidos / turnos trabalhados
5	Algum site tem mais chamados por técnico que os outros?	                                                      chamados / técnicos ativos, por site e por mês
6	Em que horários e dias da semana se concentram as aberturas? E existe técnico de plantão nesses horários?	  chamados por hora e dia × técnicos por turno
7	Quais equipamentos geram mais chamados, e qual a taxa de atraso de cada um?	                                  volume, % dos atrasos e % de atraso dentro do tipo
8	Quais tipos de falha mais acontecem, e quais mais atrasam?	                                                  mesmas métricas da 7, por tipo de falha
9	O % fora do SLA melhorou ou piorou ao longo do ano?	                                                          % fora do SLA por mês
10	Que % dos chamados é reincidente (o mesmo equipamento com nova falha em até 30 dias)?	                      chamados reincidentes / total



sites            1 row = 1 data center
  site_id (PK) | site_name | city

technicians      1 row = 1 technician
  technician_id (PK) | name | site_id (FK) | shift   -- morning / afternoon / night
  hire_date

equipment        1 row = 1 physical unit
  equipment_id (PK) | site_id (FK) | equipment_type   -- UPS, chiller, PDU, server, switch...
  model | install_date

sla_policy       1 row = 1 priority
  priority (PK) | resolution_hours | first_response_hours

tickets          1 row = 1 ticket   <- fact table
  ticket_id (PK) | equipment_id (FK) | technician_id (FK) | priority (FK)
  failure_type | opened_at | first_response_at | closed_at

timesheet        1 row = 1 technician on 1 day
  technician_id (FK) | work_date | clock_in | clock_out
  PK = (technician_id, work_date)

1 tickets + sla_policy + equipment + sites
2 tickets + equipment + sites
3 tickets + sla_policy
4 tickets + technicians + timesheet
5 tickets + technicians + site
6 tickets + technicians + timesheet
7 tickets + equipment + sla_policy
8 tickets + sla_policy
9 tickets + sla_policy
10 tickets + equipment

what you checked;
how many cases you found;
what you decided to do, and why.