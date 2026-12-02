package com.adidas.inventario.service;

import com.adidas.inventario.dto.RecomendacionDTO;
import com.adidas.inventario.dto.RecomendacionDTO.ProductoSimilarDTO;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.beans.factory.annotation.Value;
import java.util.List;

@Service
public class RecomendacionService {

    private final RestTemplate restTemplate;
    @Value("${adidas.ml.url}/recomendar/")
private String PYTHON_API_URL;

    public RecomendacionService() {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(4000);
        factory.setReadTimeout(8000);
        this.restTemplate = new RestTemplate(factory);
    }

    public List<ProductoSimilarDTO> obtenerSimilares(String idProd) {
        try {
            RecomendacionDTO respuesta = restTemplate.getForObject(
                PYTHON_API_URL + "{id}",
                RecomendacionDTO.class,
                idProd
            );
            if (respuesta == null || respuesta.getRecomendaciones() == null) {
                throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "El servicio de recomendaciones devolvió una respuesta incompleta");
            }
            return respuesta.getRecomendaciones();
        } catch (RestClientResponseException e) {
            if (e.getStatusCode().value() == 404) {
                throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "El producto no existe en el catálogo del recomendador", e);
            }
            throw new ResponseStatusException(
                HttpStatus.SERVICE_UNAVAILABLE,
                "El servicio de recomendaciones no está disponible. Revisa Python y su conexión con MySQL", e);
        } catch (RestClientException e) {
            throw new ResponseStatusException(
                HttpStatus.SERVICE_UNAVAILABLE,
                "No se pudo conectar con el servicio de recomendaciones", e);
        }
    }
}
