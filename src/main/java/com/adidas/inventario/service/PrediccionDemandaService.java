package com.adidas.inventario.service;

import org.springframework.beans.factory.annotation.Value;
import com.adidas.inventario.dto.ForecastResponseDTO;
import com.adidas.inventario.dto.ForecastResponseDTO.ItemPrediccionDTO;
import com.adidas.inventario.model.PrediccionDemanda;
import com.adidas.inventario.repository.PrediccionDemandaRepository;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;
import java.util.UUID;
import java.util.Locale;

@Service
public class PrediccionDemandaService {

    @Autowired
    private PrediccionDemandaRepository prediccionRepository;

    private final RestTemplate restTemplate;
    @Value("${adidas.ml.url}/predecir?horizonte=")
private String PYTHON_FORECAST_URL;

    public PrediccionDemandaService() {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(5000);
        factory.setReadTimeout(15000);
        this.restTemplate = new RestTemplate(factory);
    }

    @Transactional
    public ForecastResponseDTO ejecutarYGuardarPrediccion(String horizonte) {
        String normalizado = horizonte == null ? "" : horizonte.strip().toUpperCase(Locale.ROOT);
        if (!List.of("SEMANAL", "MENSUAL").contains(normalizado)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                "El horizonte debe ser SEMANAL o MENSUAL");
        }
        ForecastResponseDTO respuesta;
        try {
            respuesta = restTemplate.getForObject(
                PYTHON_FORECAST_URL + normalizado,
                ForecastResponseDTO.class
            );
        } catch (RestClientResponseException e) {
            if (e.getStatusCode().value() == 422) {
                throw new ResponseStatusException(HttpStatus.valueOf(422),
                    "Historial insuficiente. Se necesita una variante con al menos nueve semanas completas desde su primera venta para entrenar y evaluar con las últimas cuatro. Se recomienda disponer de seis meses o más de ventas", e);
            }
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                "No se pudo consultar la predicción. Revisa el servicio Python y su conexión con MySQL", e);
        } catch (RestClientException e) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                "No se pudo conectar con el servicio de predicción", e);
        }
        if (respuesta == null || respuesta.getPredicciones() == null
                || respuesta.getMetricasEvaluacion() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,
                "El servicio de predicción devolvió una respuesta incompleta");
        }

        if (!respuesta.getPredicciones().isEmpty()) {
            LocalDateTime ahora = LocalDateTime.now(ZoneId.of("America/Lima"));
            for (ItemPrediccionDTO item : respuesta.getPredicciones()) {
                PrediccionDemanda entidad = new PrediccionDemanda();
                entidad.setIdPrediccion(UUID.randomUUID().toString());
                entidad.setIdProd(item.getIdProd());
                entidad.setHorizonte(respuesta.getHorizonte());
                entidad.setPeriodoObjetivo(respuesta.getPeriodoObjetivo());
                entidad.setCantidadEstimada(item.getCantidadEstimada());
                entidad.setStockActual(item.getStockActual());
                entidad.setDeficitEstimado(item.getDeficitEstimado());
                entidad.setMaeModelo(respuesta.getMetricasEvaluacion().getMaePares());
                entidad.setFechaGeneracion(ahora);
                prediccionRepository.save(entidad);
            }
        }
        return respuesta;
    }

    public List<PrediccionDemanda> listarHistorialGuardado() {
        return prediccionRepository.findTop20ByOrderByFechaGeneracionDesc();
    }
}

